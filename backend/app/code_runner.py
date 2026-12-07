# -*- coding: utf-8 -*-
"""学生代码安全检查与沙箱运行（作业批改模块的内嵌运行环境）。

支持语言：Python / Java / C / C++ / JavaScript（Node）。

安全顺序是硬性的：先静态安全检查、通过后才许运行，检查不通过绝不执行。

两道防线：
1. 静态安全检查（运行前）：Python 用 AST 扫描（危险导入/危险调用/dunder
   逃逸）；其余语言用危险模式扫描（系统命令、进程派生、网络、文件等
   关键字面量匹配，属启发式拦截）。同时限制代码长度，Python 另限
   语法树规模，防解析层面的资源耗尽。
2. 沙箱运行（检查通过后）：独立子进程在空临时目录中编译/运行，
   环境变量只保留最小集合；POSIX 下用 rlimit 限制 CPU 时间、内存、
   单文件大小与打开文件数；墙钟超时强杀，输出超限截断。服务器未安装
   某语言工具链时如实返回 unavailable，不假装能跑。

定位说明：这是课程项目级的沙箱（静态检查 + 子进程 + 资源上限），
不是容器级隔离；答辩口径如实说明，生产环境应再上容器/微虚拟机隔离。
"""
import ast
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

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


def build_command(language: str, code: str, td: str):
    """为交互终端准备启动命令：写源码、C/C++ 先编译，返回 (cmd, mem_mb, error)。

    error 为 None 表示可运行；否则是 (status, message)，status 口径与
    一次性运行一致（unavailable / compile_error / timeout）。Java 走源码
    文件模式直接运行，编译错误会像真实终端一样打印在终端里。
    """
    if language == "Python":
        script = _write(td, "main.py", code)
        return [sys.executable, "-I", "-u", script], 512, None
    if language == "JavaScript":
        if not shutil.which("node"):
            return None, None, ("unavailable", "服务器尚未安装 Node.js，该语言环境不可用")
        script = _write(td, "main.js", code)
        return ["node", "--max-old-space-size=256", script], None, None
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
            return None, None, ("timeout", "编译超时，已强制停止")
        if comp.returncode != 0:
            return None, None, ("compile_error", (comp.stderr or "")[:2000] or "编译失败")
        return [app], 512, None
    if language == "Java":
        if not shutil.which("java"):
            return None, None, ("unavailable", "服务器尚未安装 JDK（java 命令），该语言环境不可用")
        _write(td, "Main.java", code)
        return ["java", "-Xmx256m", "Main.java"], None, None
    return None, None, ("unavailable", f"暂不支持 {language}")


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


def _write(td, name, code):
    path = os.path.join(td, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    return path


def _execute(language: str, code: str, td: str, timeout: int):
    """编译（按需）并运行，返回 (status, stdout, stderr)。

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


def run_code(code: str, language: str = "Python", timeout: int = None) -> dict:
    """先安全检查、通过后在沙箱子进程中编译/运行，返回结构化结果。

    返回：{status: blocked|ok|error|timeout|compile_error|unavailable,
           issues, stdout, stderr, duration_ms}
    """
    started = time.time()
    issues = check_code(code, language)
    if issues:
        return {"status": "blocked", "issues": issues, "stdout": "",
                "stderr": "", "duration_ms": 0}
    timeout = max(1, min(int(timeout or RUN_TIMEOUTS.get(language, 3)), 8))
    with tempfile.TemporaryDirectory(prefix="edu-run-") as td:
        try:
            status, out, err = _execute(language, code, td, timeout)
        except subprocess.TimeoutExpired as e:
            status, out, err = "timeout", _as_text(e.stdout), _as_text(e.stderr)
    return {"status": status, "issues": [],
            "stdout": _truncate(out), "stderr": _truncate(err),
            "duration_ms": int((time.time() - started) * 1000)}
