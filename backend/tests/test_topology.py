"""课程知识拓扑：与课程目录严格同步（一章一节点），需登录；内容未变走缓存。"""
from conftest import auth


def test_topology_requires_login(client):
    r = client.get("/api/ai/topology/1")
    assert r.status_code == 401, r.text


def test_topology_generated_from_course_content(client, student_token):
    detail = client.get("/api/courses/1").json()
    chapter_ids = {ch["id"] for ch in detail["chapters"]}
    assert chapter_ids, "种子课程 1 应有章节"
    r = client.get("/api/ai/topology/1", headers=auth(student_token))
    assert r.status_code == 200, r.text
    data = r.json()
    # 拓扑来源如实标注为目录生成
    assert data["source"] == "catalog"
    assert data["cached"] is False
    # 与课程目录严格同步：节点与章节一一对应（数量相等、章节全覆盖）
    assert len(data["nodes"]) == len(chapter_ids)
    assert {n["chapter_id"] for n in data["nodes"]} == chapter_ids
    assert all(n["label"] for n in data["nodes"])
    # 边为相邻章节的先后链：数量 = 章节数 - 1，两端有效且无自环
    ids = {n["id"] for n in data["nodes"]}
    assert len(data["edges"]) == len(chapter_ids) - 1
    for e in data["edges"]:
        assert e["from"] in ids and e["to"] in ids and e["from"] != e["to"]


def test_topology_cached_when_content_unchanged(client, student_token):
    client.get("/api/ai/topology/1", headers=auth(student_token))
    r = client.get("/api/ai/topology/1", headers=auth(student_token))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["cached"] is True
    assert len(data["nodes"]) >= 1


def test_topology_course_not_found(client, student_token):
    r = client.get("/api/ai/topology/999999", headers=auth(student_token))
    assert r.status_code == 404, r.text
