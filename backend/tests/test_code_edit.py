# -*- coding: utf-8 -*-
"""AI 改码接口测试：POST /api/ai/code-edit（AI 编程工坊）。

测试环境无大模型 Key：应如实降级——原样返回代码、source=rule-mock、
说明规则模式不具备改码能力，绝不假装改过。
"""
from tests.conftest import auth

CODE = "for i in range(10):\n    print(i)"


def test_code_edit_requires_login(client):
    r = client.post("/api/ai/code-edit", json={"code": CODE, "instruction": "改成递归"})
    assert r.status_code == 401


def test_code_edit_rule_mock_returns_original(client, student_token):
    r = client.post("/api/ai/code-edit", headers=auth(student_token),
                    json={"code": CODE, "instruction": "改成递归写法"})
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["source"] == "rule-mock"
    assert data["code"] == CODE
    assert "未做任何修改" in data["explanation"]


def test_code_edit_empty_code_400(client, student_token):
    r = client.post("/api/ai/code-edit", headers=auth(student_token),
                    json={"code": "   ", "instruction": "改一下"})
    assert r.status_code == 400


def test_code_edit_rejects_unknown_language(client, student_token):
    r = client.post("/api/ai/code-edit", headers=auth(student_token),
                    json={"code": CODE, "language": "Ruby", "instruction": "改一下"})
    assert r.status_code == 422


def test_code_edit_empty_instruction_422(client, student_token):
    r = client.post("/api/ai/code-edit", headers=auth(student_token),
                    json={"code": CODE, "instruction": ""})
    assert r.status_code == 422
