"""付费课程内容锁定：付费成功前隐藏章节视频/文档，付费后解锁；
免费课程、管理员不受影响；拓扑在锁定时只按章节标题生成。"""
from conftest import auth

CHAPTERS = [
    {"title": "第一章 付费内容概述", "sort": 1, "duration_minutes": 30,
     "video_url": "https://example.com/v1.mp4", "doc_url": "https://example.com/d1.pdf"},
    {"title": "第二章 付费内容核心", "sort": 2, "duration_minutes": 45,
     "video_url": "https://example.com/v2.mp4", "doc_url": "https://example.com/d2.pdf"},
]


def _create_paid_course(client, admin_token, is_free=False, price=99.0):
    import uuid
    teachers = client.get("/api/admin/teachers", headers=auth(admin_token)).json()
    r = client.post("/api/courses", headers=auth(admin_token), json={
        "title": "付费锁定测试课" + uuid.uuid4().hex[:6], "category": "理论", "level": "入门",
        "is_free": is_free, "price": price, "teacher_id": teachers[0]["id"],
        "chapters": CHAPTERS})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_paid_course_content_hidden_before_payment(client, admin_token, new_student):
    cid = _create_paid_course(client, admin_token)
    token, _uid, _name = new_student
    detail = client.get(f"/api/courses/{cid}", headers=auth(token)).json()
    assert detail["content_locked"] is True
    # 目录标题可见（供试看决策），但视频/文档地址不下发
    assert [ch["title"] for ch in detail["chapters"]] == [c["title"] for c in CHAPTERS]
    assert all(ch["video_url"] is None and ch["doc_url"] is None
               for ch in detail["chapters"])


def test_paid_course_content_hidden_for_anonymous(client, admin_token):
    cid = _create_paid_course(client, admin_token)
    detail = client.get(f"/api/courses/{cid}").json()
    assert detail["content_locked"] is True
    assert all(ch["video_url"] is None for ch in detail["chapters"])


def test_paid_course_unlocked_after_payment(client, admin_token, new_student):
    cid = _create_paid_course(client, admin_token)
    token, _uid, _name = new_student
    start = client.post(f"/api/courses/{cid}/start", headers=auth(token)).json()
    assert start["type"] == "order", start
    pay = client.post(f"/api/courses/orders/{start['order']['id']}/pay",
                      headers=auth(token))
    assert pay.status_code == 200, pay.text
    detail = client.get(f"/api/courses/{cid}", headers=auth(token)).json()
    assert detail["content_locked"] is False
    assert detail["chapters"][0]["video_url"] == "https://example.com/v1.mp4"
    assert detail["chapters"][0]["doc_url"] == "https://example.com/d1.pdf"


def test_free_course_never_locked(client, admin_token, new_student):
    cid = _create_paid_course(client, admin_token, is_free=True, price=0)
    token, _uid, _name = new_student
    detail = client.get(f"/api/courses/{cid}", headers=auth(token)).json()
    assert detail["content_locked"] is False
    assert detail["chapters"][0]["video_url"] == "https://example.com/v1.mp4"


def test_admin_not_locked_on_paid_course(client, admin_token):
    cid = _create_paid_course(client, admin_token)
    detail = client.get(f"/api/courses/{cid}", headers=auth(admin_token)).json()
    assert detail["content_locked"] is False
    assert detail["chapters"][0]["video_url"] == "https://example.com/v1.mp4"


def test_companion_refuses_content_before_payment(client, admin_token, new_student):
    cid = _create_paid_course(client, admin_token)
    token, _uid, _name = new_student
    r = client.post("/api/ai/qa", headers=auth(token), json={
        "question": "帮我总结本课重点，梯度下降是什么？", "course_id": cid})
    assert r.status_code == 200, r.text
    data = r.json()
    # 未购时小艾直接返回付费提示，不走大模型/规则答疑，内容零泄露
    assert data["source"] == "locked"
    assert "付费课程" in data["answer"] and "购买" in data["answer"]
    assert "梯度下降的核心" not in data["answer"]


def test_companion_answers_after_payment(client, admin_token, new_student):
    cid = _create_paid_course(client, admin_token)
    token, _uid, _name = new_student
    start = client.post(f"/api/courses/{cid}/start", headers=auth(token)).json()
    client.post(f"/api/courses/orders/{start['order']['id']}/pay", headers=auth(token))
    r = client.post("/api/ai/qa", headers=auth(token), json={
        "question": "这门课主要讲什么？", "course_id": cid})
    assert r.status_code == 200, r.text
    assert r.json()["source"] != "locked"


def test_topology_still_available_while_locked(client, admin_token, new_student):
    cid = _create_paid_course(client, admin_token)
    token, _uid, _name = new_student
    r = client.get(f"/api/ai/topology/{cid}", headers=auth(token))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["nodes"], "锁定时拓扑应按章节标题生成，不为空"
    ids = {n["id"] for n in data["nodes"]}
    assert all(e["from"] in ids and e["to"] in ids for e in data["edges"])
