# -*- coding: utf-8 -*-
"""交互式终端会话（AI 编程工坊的真·实时终端）。

链路：浏览器 xterm.js ←WebSocket→ 本模块 ←PTY→ 学生代码子进程，
程序打印一句、学生敲一行，input()/scanf/Scanner 都能实时来回。

安全口径与一次性运行完全一致：先过 code_runner.check_code 静态检查，
通过后才在 PTY 下启动进程；隔离模式同样由 CODE_RUNNER 决定——
subprocess 模式下子进程受同一套 rlimit 资源上限约束；docker 模式下
PTY 桥接 docker CLI、学生代码跑在一次性容器内（断网/限额/只读根
文件系统），会话结束按容器名 kill 防孤儿容器。另外加三道会话级
护栏——单会话最长 120 秒、空闲 90 秒自动终止、输出总量上限
（防死循环刷屏）。同一账号同时只保留一个会话，新开终止旧的。

已知边界：docker 模式下终端尺寸以会话启动时的 PTY 尺寸为准，运行中
改窗口大小不一定同步进容器；停止会话靠页面「停止」按钮或断开连接
强杀整个进程组（docker 模式另加 docker kill 点名容器）。
"""
import asyncio
import codecs
import fcntl
import os
import pty
import shutil
import signal
import struct
import subprocess
import tempfile
import termios
import time

from . import code_runner

MAX_SESSION_SECONDS = 120     # 单个会话最长存活（秒）
MAX_IDLE_SECONDS = 90         # 无输入输出超过这么久自动终止（秒）
MAX_OUTPUT_CHARS = 200_000    # 会话输出总量上限（字节近似），防刷屏

_sessions = {}  # user_id -> 会话字典（同一账号同时只有一个）


def _set_winsize(fd, cols, rows):
    """把终端窗口尺寸同步给 PTY（前端 xterm 尺寸变化时调用）。"""
    try:
        fcntl.ioctl(fd, termios.TIOCSWINSZ,
                    struct.pack("HHHH", max(5, rows), max(20, cols), 0, 0))
    except OSError:
        pass


def kill_session(user_id):
    """终止并清理某账号的当前会话（进程组强杀 + 关 PTY + 删临时目录）。

    docker 模式必须先按容器名 docker kill：只杀 docker CLI 的话容器
    会脱离桥接继续运行成孤儿，--rm 也不会触发。
    """
    session = _sessions.pop(user_id, None)
    if not session:
        return
    if session.get("container"):
        try:
            subprocess.run(["docker", "kill", session["container"]],
                           capture_output=True, timeout=10)
        except Exception:
            pass
    proc = session["proc"]
    try:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass
    try:
        proc.wait(timeout=2)
    except Exception:
        pass
    try:
        os.close(session["master_fd"])
    except OSError:
        pass
    shutil.rmtree(session["td"], ignore_errors=True)


def spawn_session(user_id, language, code):
    """安全检查通过的前提下启动 PTY 会话；返回 (session, error) 二选一。

    error 形状与一次性运行一致：(status, message)。
    """
    kill_session(user_id)
    td = tempfile.mkdtemp(prefix="edu-term-")
    cmd, mem_mb, error, container = code_runner.build_command(language, code, td)
    if error:
        shutil.rmtree(td, ignore_errors=True)
        return None, error
    master_fd, slave_fd = pty.openpty()
    _set_winsize(master_fd, 100, 30)
    env = {"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8",
           "PYTHONIOENCODING": "utf-8", "TERM": "xterm-256color"}
    try:
        proc = subprocess.Popen(
            cmd, cwd=td, stdin=slave_fd, stdout=slave_fd, stderr=slave_fd,
            env=env, start_new_session=True,
            # docker 模式下限额由容器参数承担，宿主侧的 docker CLI 不再套
            # rlimit（RLIMIT_AS 等会误伤 Go 编写的 CLI 本身）
            preexec_fn=(code_runner.make_preexec(MAX_SESSION_SECONDS + 30, mem_mb)
                        if os.name == "posix" and not container else None))
    finally:
        os.close(slave_fd)
    session = {"proc": proc, "master_fd": master_fd, "td": td,
               "container": container,
               "started": time.time(), "last_active": time.time(),
               "out_bytes": 0}
    _sessions[user_id] = session
    return session, None


def _read_chunk(fd):
    """在执行器线程里阻塞读一块 PTY 输出；EOF/出错返回空字节。"""
    try:
        return os.read(fd, 4096)
    except OSError:
        return b""


async def run_terminal(websocket, user_id, language, code):
    """驱动一个会话直到进程退出、超时、空闲或前端断开；结束后回 exit 消息。

    websocket 由路由层完成鉴权与 accept 后传入；本函数负责收发协议：
    入 {type: input|resize, ...}，出 {type: output|exit|compile_error|...}。
    """
    session, error = spawn_session(user_id, language, code)
    if error:
        status, message = error
        await websocket.send_json({"type": status, "message": message})
        return
    proc = session["proc"]
    master_fd = session["master_fd"]
    loop = asyncio.get_running_loop()
    decoder = codecs.getincrementaldecoder("utf-8")("replace")
    stop = asyncio.Event()

    async def pump_output():
        while not stop.is_set():
            chunk = await loop.run_in_executor(None, _read_chunk, master_fd)
            if not chunk:
                break
            session["last_active"] = time.time()
            session["out_bytes"] += len(chunk)
            if session["out_bytes"] > MAX_OUTPUT_CHARS:
                try:
                    await websocket.send_json(
                        {"type": "output", "data": "\r\n[输出过多，会话已终止]\r\n"})
                except Exception:
                    pass
                break
            text = decoder.decode(chunk)
            if text:
                try:
                    await websocket.send_json({"type": "output", "data": text})
                except Exception:
                    break
        stop.set()

    async def pump_input():
        try:
            while not stop.is_set():
                msg = await websocket.receive_json()
                if not isinstance(msg, dict):
                    continue
                session["last_active"] = time.time()
                if msg.get("type") == "input":
                    data = str(msg.get("data") or "")
                    if data:
                        try:
                            os.write(master_fd, data.encode("utf-8", "replace"))
                        except OSError:
                            break
                elif msg.get("type") == "resize":
                    _set_winsize(master_fd, int(msg.get("cols") or 100),
                                 int(msg.get("rows") or 30))
        except Exception:
            pass  # 前端断开/协议异常都按会话结束处理
        stop.set()

    async def watchdog():
        while not stop.is_set():
            await asyncio.sleep(0.5)
            now = time.time()
            if proc.poll() is not None:
                break
            note = None
            if now - session["started"] > MAX_SESSION_SECONDS:
                note = "\r\n[会话超过 120 秒上限，已终止]\r\n"
            elif now - session["last_active"] > MAX_IDLE_SECONDS:
                note = "\r\n[长时间无输入输出，会话已终止]\r\n"
            if note:
                try:
                    await websocket.send_json({"type": "output", "data": note})
                except Exception:
                    pass
                break
        stop.set()

    tasks = [asyncio.create_task(pump_output()),
             asyncio.create_task(pump_input()),
             asyncio.create_task(watchdog())]
    await stop.wait()
    for task in tasks:
        task.cancel()
    kill_session(user_id)
    try:
        await websocket.send_json({"type": "exit", "code": proc.returncode})
    except Exception:
        pass
