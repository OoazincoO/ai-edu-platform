"""审计#5：编辑课程章节——回填全量更新保留 id、缩减保护、无 chapters 不动目录、悬空定位修正。"""
from conftest import auth


_TITLES = {}  # cid -> 课程标题（建课同名判重后每门课标题唯一，PUT 时回填原标题）


def _mk_course(client, teacher_token, admin_token, n=3):
    import uuid
    tid = client.get("/api/admin/teachers", headers=auth(admin_token)).json()[0]["id"]
    title = f"章节保护测试课-{uuid.uuid4().hex[:6]}"
    body = {"title": title, "category": "理论", "level": "入门",
            "is_free": True, "price": 0, "teacher_id": tid,
            "chapters": [{"title": f"第{i+1}章", "sort": i + 1, "duration_minutes": 30}
                         for i in range(n)]}
    r = client.post("/api/courses", headers=auth(teacher_token), json=body)
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    _TITLES[cid] = title
    detail = client.get(f"/api/courses/{cid}", headers=auth(teacher_token)).json()
    return cid, tid, detail["chapters"]


def _put(client, token, cid, tid, chapters, **kw):
    body = {"title": _TITLES[cid], "category": "理论", "level": "入门",
            "is_free": True, "price": 0, "teacher_id": tid, "chapters": chapters}
    body.update(kw)
    return client.put(f"/api/courses/{cid}", headers=auth(token), json=body)


def test_full_update_preserves_chapter_ids(client, teacher_token, admin_token):
    cid, tid, chapters = _mk_course(client, teacher_token, admin_token)
    edited = [dict(ch, title=ch["title"] + "·改") for ch in chapters]
    r = _put(client, teacher_token, cid, tid, edited)
    assert r.status_code == 200, r.text
    after = client.get(f"/api/courses/{cid}").json()["chapters"]
    assert [c["id"] for c in after] == [c["id"] for c in chapters]  # id 全部保留
    assert all(c["title"].endswith("·改") for c in after)


def test_shrink_blocked_without_confirm(client, teacher_token, admin_token):
    cid, tid, chapters = _mk_course(client, teacher_token, admin_token)
    one = [dict(chapters[0])]
    r = _put(client, teacher_token, cid, tid, one)
    assert r.status_code == 400, r.text  # 3 章 → 1 章，未确认应被拒
    assert len(client.get(f"/api/courses/{cid}").json()["chapters"]) == 3
    r = _put(client, teacher_token, cid, tid, one, confirm_shrink=True)
    assert r.status_code == 200, r.text
    after = client.get(f"/api/courses/{cid}").json()["chapters"]
    assert len(after) == 1 and after[0]["id"] == chapters[0]["id"]


def test_put_without_chapters_keeps_directory(client, teacher_token, admin_token):
    cid, tid, chapters = _mk_course(client, teacher_token, admin_token)
    body = {"title": "改个标题", "category": "理论", "level": "入门",
            "is_free": True, "price": 0, "teacher_id": tid}
    r = client.put(f"/api/courses/{cid}", headers=auth(teacher_token), json=body)
    assert r.status_code == 200, r.text
    assert len(client.get(f"/api/courses/{cid}").json()["chapters"]) == 3


def test_dangling_last_chapter_fixed(client, teacher_token, admin_token, new_student):
    token, uid, name = new_student
    cid, tid, chapters = _mk_course(client, teacher_token, admin_token)
    client.post(f"/api/courses/{cid}/start", headers=auth(token))
    ch2 = chapters[1]["id"]
    r = client.put(f"/api/courses/{cid}/progress", headers=auth(token),
                   json={"progress": 30, "last_chapter_id": ch2})
    assert r.status_code == 200, r.text
    # 教师删掉第 2 章（保留 1、3 章：3→2 不触发缩减保护）
    keep = [dict(chapters[0]), dict(chapters[2])]
    r = _put(client, teacher_token, cid, tid, keep)
    assert r.status_code == 200, r.text
    recs = client.get("/api/courses/my/learning", headers=auth(token)).json()
    rec = next(x for x in recs if x["course_id"] == cid)
    assert rec["last_chapter_id"] is None  # 悬空定位已被修正
