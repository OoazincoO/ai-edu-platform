# -*- coding: utf-8 -*-
"""代码片段保存测试（AI 编程工坊）：/api/ai/snippets 的增删改查与账号隔离。

片段只属于本人：别人看不到、改不了、删不了（统一 404，不泄露存在性）。
"""
from tests.conftest import auth, login

BODY = {"title": "两数之和", "language": "Python", "code": "print(1 + 2)"}


def test_snippets_require_login(client):
    assert client.get("/api/ai/snippets").status_code == 401
    assert client.post("/api/ai/snippets", json=BODY).status_code == 401


def test_create_list_update_delete(client, student_token):
    created = client.post("/api/ai/snippets", headers=auth(student_token), json=BODY)
    assert created.status_code == 200, created.text
    snippet = created.json()
    assert snippet["title"] == "两数之和" and snippet["code"] == "print(1 + 2)"

    rows = client.get("/api/ai/snippets", headers=auth(student_token)).json()
    assert [r["id"] for r in rows] == [snippet["id"]]

    updated = client.put(f"/api/ai/snippets/{snippet['id']}",
                         headers=auth(student_token),
                         json={"title": "改名版", "language": "JavaScript",
                               "code": "console.log(3)"})
    assert updated.status_code == 200
    assert updated.json()["title"] == "改名版"
    assert updated.json()["language"] == "JavaScript"

    assert client.delete(f"/api/ai/snippets/{snippet['id']}",
                         headers=auth(student_token)).json() == {"deleted": True}
    assert client.get("/api/ai/snippets", headers=auth(student_token)).json() == []


def test_snippets_isolated_per_user(client, student_token, new_student):
    other_token, _, _ = new_student
    mine = client.post("/api/ai/snippets", headers=auth(student_token),
                       json=BODY).json()
    # 别人列表里没有我的片段
    assert client.get("/api/ai/snippets", headers=auth(other_token)).json() == []
    # 别人改/删我的片段：统一 404
    assert client.put(f"/api/ai/snippets/{mine['id']}", headers=auth(other_token),
                      json=BODY).status_code == 404
    assert client.delete(f"/api/ai/snippets/{mine['id']}",
                         headers=auth(other_token)).status_code == 404
    # 我的片段还在
    rows = client.get("/api/ai/snippets", headers=auth(student_token)).json()
    assert len(rows) == 1


def test_snippet_validation(client, student_token):
    # 空标题 422；非法语言 422
    assert client.post("/api/ai/snippets", headers=auth(student_token),
                       json={"title": "", "code": "x"}).status_code == 422
    assert client.post("/api/ai/snippets", headers=auth(student_token),
                       json={"title": "t", "language": "Ruby",
                             "code": "x"}).status_code == 422
