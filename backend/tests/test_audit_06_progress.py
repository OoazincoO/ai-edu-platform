"""审计#6/#7：章节完成驱动进度、进度只增不减、last_chapter_id 归属校验、时长累加口径。"""
from conftest import auth


def _free_course_with_chapters(client):
    items = client.get("/api/courses", params={"is_free": True, "size": 100}).json()["items"]
    for c in items:
        detail = client.get(f"/api/courses/{c['id']}").json()
        if len(detail["chapters"]) == 3:
            return c["id"], detail["chapters"]
    raise AssertionError("种子里应有 3 章的免费课程")


def test_chapter_completion_drives_progress(client, new_student):
    token, uid, name = new_student
    cid, chapters = _free_course_with_chapters(client)
    client.post(f"/api/courses/{cid}/start", headers=auth(token))
    ch1 = chapters[0]
    r = client.post(f"/api/courses/{cid}/chapters/{ch1['id']}/complete", headers=auth(token))
    assert r.status_code == 200, r.text
    rec = r.json()
    assert abs(rec["progress"] - 33.3) < 0.2  # 1/3 章
    assert rec["study_minutes"] == ch1["duration_minutes"]  # 时长按章节累加
    assert rec["last_chapter_id"] == ch1["id"]  # 续学定位推进
    # 重复完成幂等：进度与时长不变
    r = client.post(f"/api/courses/{cid}/chapters/{ch1['id']}/complete", headers=auth(token))
    assert r.json()["study_minutes"] == ch1["duration_minutes"]
    # 学完全部 → 100% 已完成
    for ch in chapters[1:]:
        r = client.post(f"/api/courses/{cid}/chapters/{ch['id']}/complete", headers=auth(token))
    assert r.json()["progress"] == 100 and r.json()["status"] == "已完成"


def test_progress_cannot_go_backwards(client, new_student):
    token, uid, name = new_student
    cid, chapters = _free_course_with_chapters(client)
    client.post(f"/api/courses/{cid}/start", headers=auth(token))
    assert client.put(f"/api/courses/{cid}/progress", headers=auth(token),
                      json={"progress": 50}).status_code == 200
    r = client.put(f"/api/courses/{cid}/progress", headers=auth(token),
                   json={"progress": 5})
    assert r.status_code == 400, r.text  # 学完后改回 5% 应被拒


def test_last_chapter_must_belong_to_course(client, new_student):
    token, uid, name = new_student
    cid, chapters = _free_course_with_chapters(client)
    client.post(f"/api/courses/{cid}/start", headers=auth(token))
    r = client.put(f"/api/courses/{cid}/progress", headers=auth(token),
                   json={"progress": 10, "last_chapter_id": 99999})
    assert r.status_code == 400, r.text  # 不存在的章节 id 不许写


def test_complete_requires_record_and_own_chapter(client, new_student):
    token, uid, name = new_student
    cid, chapters = _free_course_with_chapters(client)
    # 未选课直接完成 → 404
    r = client.post(f"/api/courses/{cid}/chapters/{chapters[0]['id']}/complete",
                    headers=auth(token))
    assert r.status_code == 404
    client.post(f"/api/courses/{cid}/start", headers=auth(token))
    # 拿别的课的章节来完成 → 404
    items = client.get("/api/courses", params={"size": 100}).json()["items"]
    other = next(c for c in items if c["id"] != cid)
    other_ch = client.get(f"/api/courses/{other['id']}").json()["chapters"][0]
    r = client.post(f"/api/courses/{cid}/chapters/{other_ch['id']}/complete",
                    headers=auth(token))
    assert r.status_code == 404
