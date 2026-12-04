"""章节媒体：章节可挂视频/文档地址，详情接口原样返回；归属校验对媒体字段同样生效。"""
from conftest import auth


def _teachers(client, admin_token):
    return client.get("/api/admin/teachers", headers=auth(admin_token)).json()


def _create_course(client, token, teacher_id, chapters, title="章节媒体测试课"):
    r = client.post("/api/courses", headers=auth(token), json={
        "title": title, "category": "理论", "level": "入门",
        "is_free": True, "price": 0, "teacher_id": teacher_id,
        "chapters": chapters})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_create_course_with_chapter_media(client, admin_token):
    tid = _teachers(client, admin_token)[0]["id"]
    cid = _create_course(client, admin_token, tid, [
        {"title": "第一章", "sort": 1, "duration_minutes": 30,
         "video_url": "https://example.com/v1.mp4", "doc_url": "https://example.com/d1.pdf"},
        {"title": "第二章", "sort": 2, "duration_minutes": 45},
    ])
    detail = client.get(f"/api/courses/{cid}").json()
    chs = sorted(detail["chapters"], key=lambda c: c["sort"])
    assert chs[0]["video_url"] == "https://example.com/v1.mp4"
    assert chs[0]["doc_url"] == "https://example.com/d1.pdf"
    assert chs[1]["video_url"] is None and chs[1]["doc_url"] is None


def test_update_chapter_media_persists(client, admin_token):
    tid = _teachers(client, admin_token)[0]["id"]
    cid = _create_course(client, admin_token, tid, [
        {"title": "唯一章", "sort": 1, "duration_minutes": 20}], title="章节媒体测试课-更新")
    detail = client.get(f"/api/courses/{cid}").json()
    ch = detail["chapters"][0]
    course = detail["course"]
    r = client.put(f"/api/courses/{cid}", headers=auth(admin_token), json={
        "title": course["title"], "category": course["category"], "level": course["level"],
        "is_free": course["is_free"], "price": course["price"], "teacher_id": tid,
        "chapters": [{"id": ch["id"], "title": ch["title"], "sort": 1, "duration_minutes": 20,
                      "video_url": "https://example.com/new.mp4", "doc_url": None}]})
    assert r.status_code == 200, r.text
    ch2 = client.get(f"/api/courses/{cid}").json()["chapters"][0]
    assert ch2["id"] == ch["id"]  # 原地更新，章节 id 不变
    assert ch2["video_url"] == "https://example.com/new.mp4"
    assert ch2["doc_url"] is None


def test_teacher_cannot_set_media_on_others_course(client, teacher_token, admin_token):
    teachers = _teachers(client, admin_token)
    other = teachers[1]
    cid = _create_course(client, admin_token, other["id"], [
        {"title": "他人章节", "sort": 1, "duration_minutes": 10}], title="章节媒体测试课-他人")
    detail = client.get(f"/api/courses/{cid}").json()
    ch = detail["chapters"][0]
    r = client.put(f"/api/courses/{cid}", headers=auth(teacher_token), json={
        "title": "章节媒体测试课-他人", "category": "理论", "level": "入门",
        "is_free": True, "price": 0, "teacher_id": other["id"],
        "chapters": [{"id": ch["id"], "title": ch["title"], "sort": 1, "duration_minutes": 10,
                      "video_url": "https://example.com/hack.mp4"}]})
    assert r.status_code == 403, r.text  # 改他人课程（含媒体）被拒
