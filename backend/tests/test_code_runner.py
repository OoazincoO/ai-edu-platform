# -*- coding: utf-8 -*-
"""代码运行环境测试：静态安全检查先行、沙箱运行在后。

安全顺序是硬性要求：被拦截的代码绝不执行（用「若执行必出现标记输出」
的代码验证 stdout 为空）；正常代码能跑出结果；死循环被超时强制停止。
"""
from app import code_runner
from tests.conftest import auth


# ---------- 静态安全检查 ----------

def test_check_blocks_dangerous_import():
    issues = code_runner.check_code("import os\nprint(os.getcwd())")
    assert issues and "os" in issues[0]["message"]


def test_check_blocks_open_and_eval():
    assert code_runner.check_code("open('a.txt')")
    assert code_runner.check_code("eval('1+1')")
    assert code_runner.check_code("import subprocess")


def test_check_blocks_dunder_escape():
    assert code_runner.check_code("x = ().__class__")


def test_check_allows_normal_code():
    assert code_runner.check_code("import math\nprint(math.sqrt(16))") == []


def test_check_reports_syntax_error():
    issues = code_runner.check_code("def f(:\n  pass")
    assert issues and "语法错误" in issues[0]["message"]


# ---------- 沙箱运行 ----------

def test_run_ok():
    r = code_runner.run_code("print('hello', 1 + 1)")
    assert r["status"] == "ok"
    assert "hello 2" in r["stdout"]


def test_run_error_shows_traceback():
    r = code_runner.run_code("print(1 / 0)")
    assert r["status"] == "error"
    assert "ZeroDivisionError" in r["stderr"]


def test_run_blocked_never_executes():
    r = code_runner.run_code("import os\nprint('SHOULD_NOT_PRINT')")
    assert r["status"] == "blocked"
    assert r["stdout"] == "" and r["issues"]


def test_run_timeout_kills_infinite_loop():
    r = code_runner.run_code("while True:\n    pass", timeout=1)
    assert r["status"] == "timeout"


# ---------- 接口层 ----------

def test_run_code_requires_login(client):
    assert client.post("/api/ai/run-code", json={"code": "print(1)"}).status_code == 401


def test_run_code_endpoint_ok(client, student_token):
    r = client.post("/api/ai/run-code", headers=auth(student_token),
                    json={"code": "print('from api')"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "ok"
    assert "from api" in r.json()["stdout"]
