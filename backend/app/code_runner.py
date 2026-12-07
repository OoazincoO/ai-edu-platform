# -*- coding: utf-8 -*-
"""学生代码安全检查与沙箱运行（作业批改模块的内嵌运行环境）。

支持语言：Python / Java / C / C++ / JavaScript（Node）。

安全顺序是硬性的：先静态安全检查、通过后才许运行，检查不通过绝不执行。

两道防线：
1. 静态安全检查（运行前）：Python 用 AST 扫描（危险导入/危险调用/dunder
   逃逸）；其余语言用危险模式扫描（系统命令、进程派生、网络、文件等
   关键字面量匹配，属启发式拦截）。同时限制代码长度，Python 另限
   语法树规模，防解析层面的资源耗尽。
2. 隔离运行（检查通过后）：两种模式，环境变量 CODE_RUNNER 切换——
   - subprocess（默认，零依赖）：独立子进程在空临时目录中编译/运行，
     环境变量只保留最小集合；POSIX 下用 rlimit 限制 CPU 时间、内存、
     单文件大小与打开文件数；墙钟超时强杀，输出超限截断。服务器未安装
     某语言工具链时如实返回 unavailable，不假装能跑。
   - docker（生产）：每次运行起一个一次性容器（镜像 edu-sandbox，
     见 backend/sandbox/Dockerfile），断网、内存/CPU/进程数限额、
     只读根文件系统、非 root 用户运行，跑完即焚；Docker 未启动或
     镜像缺失时如实返回 unavailable，绝不静默降级到子进程模式。
"""
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid

from .config import CODE_RUNNER, SANDBOX_IMAGE

MAX_CODE_LEN = 6000          # 代码最长字符数（与 RunCodeIn 的 Field 上限一致）
MAX_AST_NODES = 3000         # Python 语法树节点上限，防超大代码耗解析资源
MAX_OUTPUT_CHARS = 8000      # stdout/stderr 各自的回传上限，超出截断
COMPILE_TIMEOUT = 10         # 编译墙钟超时（秒）

SUPPORTED_LANGUAGES = ("Python", "Java", "C", "C++", "JavaScript")
# 各语言运行墙钟超时（秒）：Java 含 JVM 启动与源码模式编译，放宽到 6
RUN_TIMEOUTS = {"Python": 3, "JavaScript": 3, "C": 3, "C++": 3, "Java": 6}

# Python 危险模块（按根模块名匹配）：文件与系统、进程与网络、序列化与动态加载等
BLOCKED_MODULES = {
    "os", "sys", "subprocess", "multiprocessing", "threading", "signal",
    "socket", "urllib", "http", "requests", "ftplib", "smtplib", "telnetlib",
    "webbrowser", "pathlib", "shutil", "glob", "tempfile", "zipfile",
    "tarfile", "io", "importlib", "pkgutil", "runpy", "code", "codeop",
    "ctypes", "pickle", "marshal", "shelve", "dbm", "resource", "pty",
}
# Python 危险内建调用：文件读写、动态执行与反射逃逸
# 注意：input() 不在此列——交互终端（app/terminal.py）正是靠它做实时输入；
# 一次性运行里调用 input() 会因无输入通道而 EOF 报错，属预期行为
BLOCKED_CALLS = {
    "open", "eval", "exec", "compile", "__import__",
    "globals", "locals", "vars", "getattr", "setattr", "delattr",
    "breakpoint", "exit", "quit", "help",
}

# 其余语言的危险模式（正则, 说明）：系统命令/进程、网络、文件与动态加载
_C_PATTERNS = [
    (r"\bsystem\s*\(", "禁止调用 system() 执行系统命令"),
    (r"\bpopen\s*\(", "禁止调用 popen() 执行系统命令"),
    (r"\bfork\s*\(", "禁止 fork 派生进程"),
    (r"\bexec[lvpe]*\s*\(", "禁止 exec 系列调用"),
    (r"\bsocket\s*\(", "禁止网络编程（socket）"),
    (r"\bremove\s*\(|\bchmod\s*\(", "禁止删除文件/改权限等操作"),
    (r"__asm", "禁止内联汇编"),
]
DENY_PATTERNS = {
    "C": _C_PATTERNS,
    "C++": _C_PATTERNS + [
        (r"std::filesystem|#include\s*<filesystem>", "禁止文件系统库（filesystem）"),
    ],
    "Java": [
        (r"Runtime\s*\.\s*getRuntime|ProcessBuilder", "禁止用 Runtime/ProcessBuilder 执行系统命令"),
        (r"java\.net|\bSocket\s*\(", "禁止网络编程（java.net/Socket）"),
        (r"java\.io\.File|new\s+File\s*\(|Files\s*\.", "禁止文件读写（File/Files）"),
        (r"Class\s*\.\s*forName|loadLibrary", "禁止反射加载与本地库加载"),
    ],
    "JavaScript": [
        (r"require\s*\(\s*['\"](fs|child_process|net|http|https|os|path|cluster|worker_threads|vm|dgram|dns)['\"]",
         "禁止引入文件/进程/网络等危险模块"),
        (r"from\s+['\"](fs|child_process|net|http|https|os|path|cluster|worker_threads|vm)['\"]",
         "禁止引入文件/进程/网络等危险模块"),
        (r"\beval\s*\(", "禁止 eval 动态执行"),
        (r"new\s+Function\s*\(", "禁止 Function 构造器动态执行"),
    ],
}
DENY_PATTERNS = {lang: [(re.compile(rx), msg) for rx, msg in pats]
                 for lang, pats in DENY_PATTERNS.items()}


def _check_python(code: str) -> list:
    """Python 静态安全检查（AST）：返回问题列表，空列表表示通过。"""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return [{"line": e.lineno or 0, "message": f"语法错误：{e.msg}（先改好语法再运行）"}]
    nodes = list(ast.walk(tree))
    if len(nodes) > MAX_AST_NODES:
        return [{"line": 0, "message": "代码结构过于庞大，请拆分或精简后再运行"}]
    issues = []
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in BLOCKED_MODULES:
                    issues.append({"line": node.lineno,
                                   "message": f"禁止导入 {alias.name} 模块（涉及文件/系统/网络等危险能力）"})
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in BLOCKED_MODULES:
                issues.append({"line": node.lineno,
                               "message": f"禁止从 {node.module} 导入（涉及文件/系统/网络等危险能力）"})
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in BLOCKED_CALLS:
                issues.append({"line": node.lineno,
                               "message": f"禁止调用 {func.id}()（动态执行/文件读写已被运行环境禁用）"})
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                issues.append({"line": node.lineno,
                               "message": f"禁止访问 {node.attr}（双下划线属性可用于绕过安全限制）"})
        elif isinstance(node, ast.Name):
            if node.id.startswith("__") and node.id.endswith("__"):
                issues.append({"line": node.lineno,
                               "message": f"禁止使用 {node.id}（双下划线名称可用于绕过安全限制）"})
    return issues


def check_code(code: str, language: str = "Python") -> list:
    """静态安全检查：返回问题列表 [{line, message}]，空列表表示通过。"""
    if language not in SUPPORTED_LANGUAGES:
        return [{"line": 0, "message": f"暂不支持 {language}，可选：{' / '.join(SUPPORTED_LANGUAGES)}"}]
    if len(code) > MAX_CODE_LEN:
        return [{"line": 0, "message": f"代码过长（{len(code)} 字符，上限 {MAX_CODE_LEN}），请精简后再运行"}]
    if language == "Python":
        return _check_python(code)
    issues = []
    for lineno, line in enumerate(code.splitlines(), 1):
        for rx, msg in DENY_PATTERNS[language]:
            if rx.search(line):
                issues.append({"line": lineno, "message": msg})
    return issues


def _make_preexec(cpu_seconds: int, mem_mb):
    """生成子进程资源上限设置函数（POSIX）：CPU 时间、内存、文件大小、句柄数。"""
    def _limit():
        import resource
        limits = [("RLIMIT_CPU", (cpu_seconds, cpu_seconds + 1)),
                  ("RLIMIT_FSIZE", (1024 * 1024, 1024 * 1024)),
                  ("RLIMIT_NOFILE", (64, 64))]
        if mem_mb:
            limits.append(("RLIMIT_AS", (mem_mb * 1024 * 1024, mem_mb * 1024 * 1024)))
        for name, value in limits:
            try:
                resource.setrlimit(getattr(resource, name), value)
            except Exception:
                pass  # 某项上限在当前平台设置不了时跳过，其余防线仍然生效
    return _limit


def make_preexec(cpu_seconds: int, mem_mb):
    """对外暴露的资源上限设置函数（交互终端会话复用同一套 rlimit）。"""
    return _make_preexec(cpu_seconds, mem_mb)


def _build_command_docker(language: str, code: str, td: str):
    """docker 模式下为交互终端准备启动命令，返回 (cmd, mem_mb, error, container)。

    终端进程本体是 docker CLI（PTY 桥接它），真正的学生代码跑在容器内；
    container 是容器名，会话结束时终端层据此 docker kill，防容器变孤儿。
    C/C++ 的编译也在容器里完成（编译产物落在挂载的工作目录里）。
    """
    if not docker_ready():
        return None, None, ("unavailable",
                            "容器运行环境未就绪：服务器 Docker 未启动或沙箱镜像缺失"), None
    os.chmod(td, 0o777)  # 容器以 nobody 运行，需要能读写挂载的工作目录
    name = f"edu-term-{uuid.uuid4().hex[:12]}"
    if language == "Python":
        _write(td, "main.py", code)
        inner = ["python3", "-I", "-u", "main.py"]
    elif language == "JavaScript":
        _write(td, "main.js", code)
        inner = ["node", "main.js"]
    elif language in ("C", "C++"):
        tool = "gcc" if language == "C" else "g++"
        src = "main.c" if language == "C" else "main.cpp"
        _write(td, src, code)
        comp_cmd = ([tool, "-O2", "-std=c11", "-o", "app", src, "-lm"] if language == "C"
                    else [tool, "-O2", "-std=c++17", "-o", "app", src])
        try:
            comp = _docker_exec(comp_cmd, td, COMPILE_TIMEOUT, mem_mb=512)
        except subprocess.TimeoutExpired:
            return None, None, ("timeout", "编译超时，已强制停止"), None
        if comp.returncode != 0:
            return None, None, ("compile_error",
                                (comp.stderr or "")[:2000] or "编译失败"), None
        inner = ["./app"]
    elif language == "Java":
        _write(td, "Main.java", code)
        inner = ["java", "-Xmx256m", "Main.java"]
    else:
        return None, None, ("unavailable", f"暂不支持 {language}"), None
    cmd = _docker_run_args(name, td, 512, "1.0", tty=True) + [SANDBOX_IMAGE] + inner
    return cmd, None, None, name


def build_command(language: str, code: str, td: str):
    """为交互终端准备启动命令：写源码、C/C++ 先编译。

    返回 (cmd, mem_mb, error, container)：error 为 None 表示可运行；否则是
    (status, message)，status 口径与一次性运行一致（unavailable /
    compile_error / timeout）。container 仅 docker 模式有值（容器名）。
    Java 走源码文件模式直接运行，编译错误会像真实终端一样打印在终端里。
    """
    if runner_mode() == "docker":
        return _build_command_docker(language, code, td)
    if language == "Python":
        script = _write(td, "main.py", code)
        return [sys.executable, "-I", "-u", script], 512, None, None
    if language == "JavaScript":
        if not shutil.which("node"):
            return None, None, ("unavailable", "服务器尚未安装 Node.js，该语言环境不可用"), None
        script = _write(td, "main.js", code)
        return ["node", "--max-old-space-size=256", script], None, None, None
    if language in ("C", "C++"):
        tool = "gcc" if language == "C" else "g++"
        if not shutil.which(tool):
            return None, None, ("unavailable", f"服务器尚未安装 {tool}，该语言环境不可用")
        src = _write(td, "main.c" if language == "C" else "main.cpp", code)
        app = os.path.join(td, "app")
        cmd = ([tool, "-O2", "-std=c11", "-o", app, src, "-lm"] if language == "C"
               else [tool, "-O2", "-std=c++17", "-o", app, src])
        try:
            comp = _exec(cmd, td, COMPILE_TIMEOUT)
        except subprocess.TimeoutExpired:
            return None, None, ("timeout", "编译超时，已强制停止"), None
        if comp.returncode != 0:
            return None, None, ("compile_error", (comp.stderr or "")[:2000] or "编译失败"), None
        return [app], 512, None, None
    if language == "Java":
        if not shutil.which("java"):
            return None, None, ("unavailable", "服务器尚未安装 JDK（java 命令），该语言环境不可用"), None
        _write(td, "Main.java", code)
        return ["java", "-Xmx256m", "Main.java"], None, None, None
    return None, None, ("unavailable", f"暂不支持 {language}"), None


def _truncate(text: str) -> str:
    if len(text) > MAX_OUTPUT_CHARS:
        return text[:MAX_OUTPUT_CHARS] + "\n…（输出过长，已截断）"
    return text


def _as_text(data) -> str:
    if data is None:
        return ""
    return data if isinstance(data, str) else data.decode("utf-8", "replace")


def _exec(cmd, cwd, timeout, mem_mb=512):
    """在沙箱约束下执行一条命令，返回 (returncode, stdout, stderr)。超时抛 TimeoutExpired。"""
    return subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
        env={"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8",
             "PYTHONIOENCODING": "utf-8"},
        preexec_fn=_make_preexec(timeout + 5, mem_mb) if os.name == "posix" else None)


# ---------------------------------------------------------------------------
# docker 模式：一次性容器隔离运行（CODE_RUNNER=docker 时启用）
# ---------------------------------------------------------------------------

def runner_mode() -> str:
    """当前隔离模式：docker 或 subprocess（随运行结果回传，供界面如实标注）。"""
    return "docker" if CODE_RUNNER == "docker" else "subprocess"


_docker_ready_cache = {"at": 0.0, "ok": False}


def docker_ready() -> bool:
    """Docker 守护进程在跑且沙箱镜像存在才算就绪（结果缓存 60 秒）。"""
    now = time.time()
    if now - _docker_ready_cache["at"] < 60:
        return _docker_ready_cache["ok"]
    ok = False
    if shutil.which("docker"):
        try:
            info = subprocess.run(["docker", "info", "--format", "{{.ServerVersion}}"],
                                  capture_output=True, text=True, timeout=8)
            img = subprocess.run(["docker", "image", "inspect", SANDBOX_IMAGE],
                                 capture_output=True, text=True, timeout=8)
            ok = info.returncode == 0 and img.returncode == 0
        except Exception:
            ok = False
    _docker_ready_cache.update(at=now, ok=ok)
    return ok


def _docker_run_args(name, td, mem_mb, cpus, tty=False):
    """一次性容器的公共隔离参数：断网、内存/CPU/进程限额、只读根文件
    系统、丢弃全部 capabilities、非 root 用户；工作目录以宿主临时目录
    挂载到 /work（编译产物与源码都在里面，容器销毁不影响宿主）。"""
    args = ["docker", "run", "--rm"]
    if tty:
        args += ["-i", "-t"]
    args += ["--name", name,
             "--network", "none",
             "--memory", f"{mem_mb}m", "--memory-swap", f"{mem_mb}m",
             "--cpus", str(cpus), "--pids-limit", "128",
             "--read-only", "--tmpfs", "/tmp:rw,size=64m",
             "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
             "--user", "65534:65534",
             "-e", "LANG=C.UTF-8", "-e", "PYTHONIOENCODING=utf-8",
             "-e", "PYTHONDONTWRITEBYTECODE=1", "-e", "HOME=/tmp",
             "-e", "TERM=xterm-256color",
             "-v", f"{td}:/work", "-w", "/work"]
    return args


def _docker_exec(inner_cmd, td, timeout, mem_mb=256, cpus="0.5"):
    """在一次性容器里执行 inner_cmd，返回 CompletedProcess。

    超时先 kill 容器再抛 TimeoutExpired（只杀 docker CLI 的话容器会
    变孤儿继续跑，必须按容器名点名 kill）。"""
    name = f"edu-run-{uuid.uuid4().hex[:12]}"
    cmd = _docker_run_args(name, td, mem_mb, cpus) + [SANDBOX_IMAGE] + inner_cmd
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            subprocess.run(["docker", "kill", name],
                           capture_output=True, timeout=10)
        except Exception:
            pass
        raise


def _execute_docker(language: str, code: str, td: str, timeout: int):
    """docker 模式的编译+运行，返回口径与 _execute_local 完全一致。"""
    if not docker_ready():
        return "unavailable", "", ("容器运行环境未就绪：服务器 Docker 未启动或沙箱镜像 "
                                   f"{SANDBOX_IMAGE} 缺失（已如实报错，未降级到子进程模式）")
    os.chmod(td, 0o777)  # 容器以 nobody 运行，需要能读写挂载的工作目录
    if language == "Python":
        _write(td, "main.py", code)
        proc = _docker_exec(["python3", "-I", "-u", "main.py"], td, timeout)
        return ("ok" if proc.returncode == 0 else "error"), proc.stdout, proc.stderr
    if language == "JavaScript":
        _write(td, "main.js", code)
        proc = _docker_exec(["node", "--max-old-space-size=256", "main.js"], td, timeout)
        return ("ok" if proc.returncode == 0 else "error"), proc.stdout, proc.stderr
    if language in ("C", "C++"):
        tool = "gcc" if language == "C" else "g++"
        src = "main.c" if language == "C" else "main.cpp"
        _write(td, src, code)
        comp_cmd = ([tool, "-O2", "-std=c11", "-o", "app", src, "-lm"] if language == "C"
                    else [tool, "-O2", "-std=c++17", "-o", "app", src])
        try:
            comp = _docker_exec(comp_cmd, td, COMPILE_TIMEOUT, mem_mb=512)
        except subprocess.TimeoutExpired:
            return "timeout", "", "编译超时，已强制停止"
        if comp.returncode != 0:
            return "compile_error", comp.stdout, comp.stderr
        proc = _docker_exec(["./app"], td, timeout)
        return ("ok" if proc.returncode == 0 else "error"), proc.stdout, proc.stderr
    if language == "Java":
        _write(td, "Main.java", code)
        proc = _docker_exec(["java", "-Xmx256m", "Main.java"], td, timeout, mem_mb=512)
        err = proc.stderr or ""
        if proc.returncode != 0 and ("error:" in err or "Error:" in err) and "Exception" not in err:
            return "compile_error", proc.stdout, err
        return ("ok" if proc.returncode == 0 else "error"), proc.stdout, err
    return "unavailable", "", f"暂不支持 {language}"


def _write(td, name, code):
    path = os.path.join(td, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    return path


def _execute_local(language: str, code: str, td: str, timeout: int):
    """subprocess 模式的编译+运行（宿主子进程 + rlimit），返回 (status, stdout, stderr)。

    status ∈ ok | error | timeout | compile_error | unavailable
    """
    if language == "Python":
        script = _write(td, "main.py", code)
        proc = _exec([sys.executable, "-I", script], td, timeout)
        return ("ok" if proc.returncode == 0 else "error"), proc.stdout, proc.stderr
    if language == "JavaScript":
        if not shutil.which("node"):
            return "unavailable", "", "服务器尚未安装 Node.js，该语言环境不可用"
        script = _write(td, "main.js", code)
        # V8 会预留很大的虚拟地址空间，RLIMIT_AS 会误杀；不设该项，
        # 靠 --max-old-space-size 限制堆内存、墙钟超时兜底（与 Java 同理）
        proc = _exec(["node", "--max-old-space-size=256", script], td, timeout, mem_mb=None)
        return ("ok" if proc.returncode == 0 else "error"), proc.stdout, proc.stderr
    if language in ("C", "C++"):
        tool = "gcc" if language == "C" else "g++"
        if not shutil.which(tool):
            return "unavailable", "", f"服务器尚未安装 {tool}，该语言环境不可用"
        src = _write(td, "main.c" if language == "C" else "main.cpp", code)
        app = os.path.join(td, "app")
        cmd = ([tool, "-O2", "-std=c11", "-o", app, src, "-lm"] if language == "C"
               else [tool, "-O2", "-std=c++17", "-o", app, src])
        try:
            comp = _exec(cmd, td, COMPILE_TIMEOUT)
        except subprocess.TimeoutExpired:
            return "timeout", "", "编译超时，已强制停止"
        if comp.returncode != 0:
            return "compile_error", comp.stdout, comp.stderr
        proc = _exec([app], td, timeout)
        return ("ok" if proc.returncode == 0 else "error"), proc.stdout, proc.stderr
    if language == "Java":
        if not shutil.which("java"):
            return "unavailable", "", "服务器尚未安装 JDK（java 命令），该语言环境不可用"
        _write(td, "Main.java", code)
        # 源码文件模式（JEP 330）：免 javac 两步，堆上限 256MB；JVM 虚拟内存
        # 预留较大，故不设 RLIMIT_AS，靠 -Xmx 与墙钟超时兜底
        proc = _exec(["java", "-Xmx256m", "Main.java"], td, timeout, mem_mb=None)
        err = proc.stderr or ""
        if proc.returncode != 0 and ("error:" in err or "Error:" in err) and "Exception" not in err:
            return "compile_error", proc.stdout, err
        return ("ok" if proc.returncode == 0 else "error"), proc.stdout, err
    return "unavailable", "", f"暂不支持 {language}"


def _execute(language: str, code: str, td: str, timeout: int):
    """按 CODE_RUNNER 分发到 docker 容器或宿主子进程实现，返回口径一致。"""
    if runner_mode() == "docker":
        return _execute_docker(language, code, td, timeout)
    return _execute_local(language, code, td, timeout)


def run_code(code: str, language: str = "Python", timeout: int = None) -> dict:
    """先安全检查、通过后在沙箱子进程中编译/运行，返回结构化结果。

    返回：{status: blocked|ok|error|timeout|compile_error|unavailable,
           issues, stdout, stderr, duration_ms, runner}
    runner 是本次实际使用的隔离模式（docker|subprocess），供前端如实标注。
    """
    started = time.time()
    issues = check_code(code, language)
    if issues:
        return {"status": "blocked", "issues": issues, "stdout": "",
                "stderr": "", "duration_ms": 0, "runner": runner_mode()}
    timeout = max(1, min(int(timeout or RUN_TIMEOUTS.get(language, 3)), 8))
    with tempfile.TemporaryDirectory(prefix="edu-run-") as td:
        try:
            status, out, err = _execute(language, code, td, timeout)
        except subprocess.TimeoutExpired as e:
            status, out, err = "timeout", _as_text(e.stdout), _as_text(e.stderr)
    return {"status": status, "issues": [],
            "stdout": _truncate(out), "stderr": _truncate(err),
            "duration_ms": int((time.time() - started) * 1000),
            "runner": runner_mode()}
