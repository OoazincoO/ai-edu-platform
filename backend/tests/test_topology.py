"""课程知识拓扑：按课程内容（章节+讲义要点）生成，需登录；内容未变走缓存。"""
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
    # 测试环境无大模型 Key，走规则降级，且如实标注来源
    assert data["source"] == "rule-mock"
    assert data["cached"] is False
    # 节点覆盖全部章节，且每个节点都标了所属章节
    assert {n["chapter_id"] for n in data["nodes"]} == chapter_ids
    assert all(n["label"] for n in data["nodes"])
    # 讲义一章一份、要点真实存在：节点应来自讲义要点（每章多点），而非仅章节标题
    assert len(data["nodes"]) >= 6
    # 边两端必须是已生成的节点，且无自环
    ids = {n["id"] for n in data["nodes"]}
    assert data["edges"], "至少应有章内/章间顺序边"
    for e in data["edges"]:
        assert e["from"] in ids and e["to"] in ids and e["from"] != e["to"]


def test_topology_cached_when_content_unchanged(client, student_token):
    client.get("/api/ai/topology/1", headers=auth(student_token))
    r = client.get("/api/ai/topology/1", headers=auth(student_token))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["cached"] is True
    assert len(data["nodes"]) >= 3


def test_topology_course_not_found(client, student_token):
    r = client.get("/api/ai/topology/999999", headers=auth(student_token))
    assert r.status_code == 404, r.text
