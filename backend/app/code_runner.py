# -*- coding: utf-8 -*-
"""学生代码安全检查与沙箱运行（作业批改模块的内嵌运行环境）。

安全顺序是硬性的：先静态安全检查、通过后才许运行，检查不通过绝不执行。

两道防线：
1. 静态安全检查（AST 扫描，运行前）：拦截危险模块导入（文件/系统/网络/
   进程/序列化等类别）、危险内建调用（open/eval/exec/input 等）与
   dunder 属性访问（__class__/__globals__ 一类沙箱逃逸手法）；
   同时限制代码长度与语法树规模，防解析层面的资源耗尽。
2. 沙箱运行（检查通过后）：独立子进程在空临时目录中运行，解释器隔离
   模式（-I），环境变量只保留最小集合；POSIX 下用 rlimit 限制 CPU 时间、
   内存、单文件大小与打开文件数；墙钟超时强杀，输出超限截断。

定位说明：这是课程项目级的沙箱（静态检查 + 子进程 + 资源上限），
不是容器级隔离；答辩口径如实说明，生产环境应再上容器/微虚拟机隔离。
"""
import ast
import os
import subprocess
import sys
import tempfile
import time

MAX_CODE_LEN = 6000          # 代码最长字符数
MAX_AST_NODES = 3000         # 语法树节点上限，防超大代码耗解析资源
MAX_OUTPUT_CHARS = 8000      # stdout/stderr 各自的回传上限，超出截断
DEFAULT_TIMEOUT = 3          # 默认墙钟超时（秒）
MAX_TIMEOUT = 5              # 超时上限（秒）

# 危险模块（按根模块名匹配）：文件与系统、进程与网络、序列化与动态加载等
BLOCKED_MODULES = {
    "os", "sys", "subprocess", "multiprocessing", "threading", "signal",
    "socket", "urllib", "http", "requests", "ftplib", "smtplib", "telnetlib",
    "webbrowser", "pathlib", "shutil", "glob", "tempfile", "zipfile",
    "tarfile", "io", "importlib", "pkgutil", "runpy", "code", "codeop",
    "ctypes", "pickle", "marshal", "shelve", "dbm", "resource", "pty",
}
# 危险内建调用：文件读写、动态执行、交互输入与反射逃逸
BLOCKED_CALLS = {
    "open", "eval", "exec", "compile", "input", "__import__",
    "globals", "locals", "vars", "getattr", "setattr", "delattr",
    "breakpoint", "exit", "quit", "help",
}


def check_code(code: str) -> list:
    """静态安全检查：返回问题列表 [{line, message}]，空列表表示通过。"""
    if len(code) > MAX_CODE_LEN:
        return [{"line": 0, "message": f"代码过长（{len(code)} 字符，上限 {MAX_CODE_LEN}），请精简后再运行"}]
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
                               "message": f"禁止调用 {func.id}()（动态执行/文件读写/交互输入已被运行环境禁用）"})
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr.endswith("__"):
                issues.append({"line": node.lineno,
                               "message": f"禁止访问 {node.attr}（双下划线属性可用于绕过安全限制）"})
        elif isinstance(node, ast.Name):
            if node.id.startswith("__") and node.id.endswith("__"):
                issues.append({"line": node.lineno,
                               "message": f"禁止使用 {node.id}（双下划线名称可用于绕过安全限制）"})
    return issues


def _limit_resources():
    """子进程资源上限（POSIX）：CPU 时间、内存、单文件大小、打开文件数。"""
    import resource
    for name, value in (("RLIMIT_CPU", (MAX_TIMEOUT + 1, MAX_TIMEOUT + 2)),
                        ("RLIMIT_AS", (512 * 1024 * 1024, 512 * 1024 * 1024)),
                        ("RLIMIT_FSIZE", (1024 * 1024, 1024 * 1024)),
                        ("RLIMIT_NOFILE", (64, 64))):
        try:
            resource.setrlimit(getattr(resource, name), value)
        except Exception:
            pass  # 某项上限在当前平台设置不了时跳过，其余防线仍然生效


def _truncate(text: str) -> str:
    if len(text) > MAX_OUTPUT_CHARS:
        return text[:MAX_OUTPUT_CHARS] + "\n…（输出过长，已截断）"
    return text


def _as_text(data) -> str:
    if data is None:
        return ""
    return data if isinstance(data, str) else data.decode("utf-8", "replace")


def run_code(code: str, timeout: int = DEFAULT_TIMEOUT) -> dict:
    """先安全检查、通过后在沙箱子进程中运行，返回结构化结果。

    返回：{status: blocked|ok|error|timeout, issues, stdout, stderr, duration_ms}
    """
    started = time.time()
    issues = check_code(code)
    if issues:
        return {"status": "blocked", "issues": issues, "stdout": "",
                "stderr": "", "duration_ms": 0}
    timeout = max(1, min(int(timeout or DEFAULT_TIMEOUT), MAX_TIMEOUT))
    with tempfile.TemporaryDirectory(prefix="edu-run-") as td:
        script = os.path.join(td, "main.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(code)
        try:
            proc = subprocess.run(
                [sys.executable, "-I", script], cwd=td,
                capture_output=True, text=True, timeout=timeout,
                env={"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8",
                     "PYTHONIOENCODING": "utf-8"},
                preexec_fn=_limit_resources if os.name == "posix" else None)
            status = "ok" if proc.returncode == 0 else "error"
            out, err = proc.stdout, proc.stderr
        except subprocess.TimeoutExpired as e:
            status = "timeout"
            out, err = _as_text(e.stdout), _as_text(e.stderr)
    return {"status": status, "issues": [],
            "stdout": _truncate(out), "stderr": _truncate(err),
            "duration_ms": int((time.time() - started) * 1000)}
