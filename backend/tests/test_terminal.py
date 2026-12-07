# -*- coding: utf-8 -*-
"""交互终端测试：WebSocket /api/ai/terminal + input() 解禁。

覆盖：未登录拒绝、危险代码在 WS 里被 blocked、Python 程序一问一答
真实跑通（input 提示 → 送入一行 → 打印结果 → 进程退出）。
"""
import pytest
from starlette.websockets import WebSocketDisconnect

from app.code_runner import check_code


def test_input_no_longer_blocked():
    issues = check_code('name = input("who?")\nprint(name)', "Python")
    assert issues == []


def test_terminal_requires_login(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/api/ai/terminal") as ws:
            ws.receive_json()


def test_terminal_blocked_code(client, student_token):
    with client.websocket_connect(
            f"/api/ai/terminal?token={student_token}") as ws:
        ws.send_json({"language": "Python", "code": "import os\nprint(1)"})
        msg = ws.receive_json()
        assert msg["type"] == "blocked"
        assert msg["issues"]


def _read_until(ws, needle, limit=30):
    """累计 output 消息直到出现目标文本，返回累计文本。"""
    buf = ""
    for _ in range(limit):
        msg = ws.receive_json()
        if msg.get("type") == "output":
            buf += msg.get("data", "")
            if needle in buf:
                return buf
    raise AssertionError(f"没等到 {needle!r}，已收到：{buf!r}")


def test_terminal_python_interactive(client, student_token):
    code = 'name = input("who? ")\nprint("hello", name)'
    with client.websocket_connect(
            f"/api/ai/terminal?token={student_token}") as ws:
        ws.send_json({"language": "Python", "code": code})
        _read_until(ws, "who?")
        ws.send_json({"type": "input", "data": "Ming\n"})
        _read_until(ws, "hello Ming")
        # 进程应自行结束，最后收到 exit
        for _ in range(30):
            msg = ws.receive_json()
            if msg.get("type") == "exit":
                assert msg.get("code") == 0
                break
        else:
            raise AssertionError("没等到 exit 消息")
