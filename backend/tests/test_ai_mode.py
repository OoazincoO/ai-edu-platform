# -*- coding: utf-8 -*-
"""AI 模式查询接口测试：GET /api/ai/mode。

前端智能答疑页顶部横幅靠这个接口实时显示真实模式（llm / rule-mock），
不再停留在写死的默认提示。测试环境不配置 LLM_API_KEY，应返回 rule-mock。
"""
from tests.conftest import auth


def test_mode_requires_login(client):
    assert client.get("/api/ai/mode").status_code == 401


def test_mode_rule_mock_without_key(client, student_token):
    r = client.get("/api/ai/mode", headers=auth(student_token))
    assert r.status_code == 200, r.text
    assert r.json() == {"mode": "rule-mock"}
