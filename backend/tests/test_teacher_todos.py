"""教师端两件套测试：教学待办（teacher-todos 五类聚合 + 状态过滤）与
课程广播（broadcast 发送/权限/历史/已读统计）。"""
from datetime import datetime, timedelta

import pytest

from app.database import SessionLocal
from app.models import (Course, LearnRecord, PracticeChangeRequest,
                        PracticeProject, PracticeRecord, Teacher, User)
from app.security import hash_password
from tests.conftest import auth, login


def _fresh_student(client):
    import uuid
    name = "tt_" + uuid.uuid4().hex[:10]
    r = client.post("/api/auth/register",
                    json={"username": name, "password": "test1234", "nickname": "学生"})
    assert r.status_code == 200, r.text
    return login(client, name, "test1234"), r.json()["id"]


def _teacher_profile(db):
    tuser = db.query(User).filter(User.username == "teacher").first()
    return db.query(Teacher).filter(Teacher.user_id == tuser.id).first()


def _get_or_make_course(title, kind="normal", category="理论"):
    db = SessionLocal()
    profile = _teacher_profile(db)
    c = db.query(Course).filter(Course.title == title).first()
    if not c:
        c = Course(title=title, category=category, tech_system="软件工程",
                   direction="编程基础", level="入门", kind=kind,
                   enroll_mode="open", is_free=True, price=0,
                   teacher_id=profile.id, status=1)
        db.add(c)
        db.commit()
        db.refresh(c)
    cid = c.id
    db.close()
    return cid


@pytest.fixture()
def tctx():
    return {"course_id": _get_or_make_course("教师待办测试课")}


def _enroll(user_id, course_id):
    db = SessionLocal()
    if not db.query(LearnRecord).filter(
            LearnRecord.user_id == user_id, LearnRecord.course_id == course_id).first():
        db.add(LearnRecord(user_id=user_id, course_id=course_id))
        db.commit()
    db.close()


def _mk_assignment(client, teacher_token, course_id, title, deadline=None):
    body = {"course_id": course_id, "title": title, "content": "完成练习"}
    if deadline is not None:
        body["deadline"] = deadline.isoformat()
    r = client.post("/api/teaching/assignments", json=body, headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _todos(client, token, course_id=None):
    r = client.get("/api/teaching/teacher-todos", headers=auth(token))
    assert r.status_code == 200, r.text
    data = r.json()
    if course_id is not None:
        data["items"] = [i for i in data["items"] if i["course_id"] == course_id]
    return data


# ---------------- 教学待办：五类聚合 ----------------

def test_todos_grade_and_deadline(client, teacher_token, tctx):
    cid = tctx["course_id"]
    token, uid = _fresh_student(client)
    _enroll(uid, cid)
    now = datetime.now()
    a_grade = _mk_assignment(client, teacher_token, cid, "待批改作业")
    _mk_assignment(client, teacher_token, cid, "两天后截止作业", now + timedelta(hours=48))

    r = client.post(f"/api/teaching/assignments/{a_grade}/submit",
                    json={"content": "我的答案"}, headers=auth(token))
    assert r.status_code == 200, r.text

    data = _todos(client, teacher_token, cid)
    grades = [i for i in data["items"] if i["type"] == "grade"]
    assert len(grades) == 1 and "待批改作业" in grades[0]["title"]
    assert grades[0]["jump"]["query"] == {"course_id": cid, "tab": "assign"}
    deadlines = [i for i in data["items"] if i["type"] == "deadline"]
    assert len(deadlines) == 1 and "两天后截止作业" in deadlines[0]["title"]
    assert data["counts"]["grade"]["total"] >= 1

    # 批改后待批改消失
    subs = client.get(f"/api/teaching/assignments/{a_grade}/submissions",
                      headers=auth(teacher_token)).json()["items"]
    sid = subs[0]["id"]
    r = client.post(f"/api/teaching/submissions/{sid}/grade",
                    json={"score": 90, "comment": "不错"}, headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    data = _todos(client, teacher_token, cid)
    assert [i for i in data["items"] if i["type"] == "grade"] == []


def test_todos_practice_grade_and_change_request(client, teacher_token):
    pcid = _get_or_make_course("教师待办实训课", kind="practice", category="实训")
    _, uid = _fresh_student(client)
    _enroll(uid, pcid)
    db = SessionLocal()
    proj = db.query(PracticeProject).filter(
        PracticeProject.course_id == pcid, PracticeProject.title == "待办项目A").first()
    if not proj:
        proj = PracticeProject(course_id=pcid, title="待办项目A", level="A级", sort=1)
        db.add(proj)
        db.flush()
    proj_b = db.query(PracticeProject).filter(
        PracticeProject.course_id == pcid, PracticeProject.title == "待办项目B").first()
    if not proj_b:
        proj_b = PracticeProject(course_id=pcid, title="待办项目B", level="B级", sort=2)
        db.add(proj_b)
        db.flush()
    rec = db.query(PracticeRecord).filter(
        PracticeRecord.student_id == uid, PracticeRecord.course_id == pcid).first()
    if not rec:
        rec = PracticeRecord(course_id=pcid, student_id=uid, project_id=proj.id,
                             stage="done", final_note="作品说明")
        db.add(rec)
        db.flush()
    ch = db.query(PracticeChangeRequest).filter(
        PracticeChangeRequest.record_id == rec.id,
        PracticeChangeRequest.status == "pending").first()
    if not ch:
        db.add(PracticeChangeRequest(
            record_id=rec.id, student_id=uid, from_project_id=proj.id,
            to_project_id=proj_b.id, reason="想换个方向", status="pending"))
    db.commit()
    db.close()

    data = _todos(client, teacher_token, pcid)
    pg = [i for i in data["items"] if i["type"] == "practice_grade"]
    assert len(pg) == 1 and pg[0]["jump"]["path"] == f"/practice/{pcid}"
    cr = [i for i in data["items"] if i["type"] == "change_request"]
    assert len(cr) == 1 and "待办项目B" in cr[0]["detail"]
    # 优先级：更换申请排在实训评分之前
    types = [i["type"] for i in data["items"]]
    assert types.index("change_request") < types.index("practice_grade")


def test_todos_warning_three_rules(client, teacher_token, tctx):
    cid = tctx["course_id"]
    token, uid = _fresh_student(client)
    _enroll(uid, cid)
    now = datetime.now()
    _mk_assignment(client, teacher_token, cid, "已过期未交作业", now - timedelta(days=1))
    r = client.post("/api/teaching/exams",
                    json={"course_id": cid, "title": "预警测验", "questions": [
                        {"qtype": "single", "content": "1+1=?",
                         "options": ["1", "2"], "answer": [1], "score": 10}]},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    exam = r.json()
    qid = exam["questions"][0]["id"]
    r = client.post(f"/api/teaching/exams/{exam['id']}/submit",
                    json={"answers": {str(qid): [0]}}, headers=auth(token))
    assert r.status_code == 200 and r.json()["score"] == 0

    data = _todos(client, teacher_token, cid)
    warns = [i for i in data["items"] if i["type"] == "warning" and i["ref_id"] == uid]
    assert len(warns) == 1
    detail = warns[0]["detail"]
    assert "尚未开始学习" in detail
    assert "1 份作业已过截止仍未提交" in detail
    assert "预警测验" in detail and "未通过" in detail


# ---------------- 教学待办：状态过滤与撤销 ----------------

def test_todos_state_ignore_defer_restore(client, teacher_token, tctx):
    cid = tctx["course_id"]
    token, uid = _fresh_student(client)
    _enroll(uid, cid)
    aid = _mk_assignment(client, teacher_token, cid, "状态过滤作业")
    client.post(f"/api/teaching/assignments/{aid}/submit",
                json={"content": "答案"}, headers=auth(token))
    data = _todos(client, teacher_token, cid)
    key = [i for i in data["items"] if i["type"] == "grade"][0]["todo_key"]

    def visible_keys():
        return [i["todo_key"] for i in _todos(client, teacher_token, cid)["items"]]

    def set_state(action):
        r = client.post("/api/teaching/teacher-todos/state",
                        json={"todo_key": key, "action": action},
                        headers=auth(teacher_token))
        assert r.status_code == 200, r.text
        return r.json()

    assert key in visible_keys()
    before = _todos(client, teacher_token)["counts"]["grade"]
    out = set_state("ignore")
    assert out["action"] == "ignore"
    assert key not in visible_keys()
    d = _todos(client, teacher_token)
    # counts 是全教师范围口径：ignore 后 total 不变、visible 恰好少 1
    assert d["counts"]["grade"]["total"] == before["total"]
    assert d["counts"]["grade"]["visible"] == before["visible"] - 1
    set_state("restore")
    assert key in visible_keys()
    out = set_state("defer")
    assert out["action"] == "defer" and out["defer_until"]
    assert key not in visible_keys()
    set_state("restore")
    assert key in visible_keys()

    # 学生无权
    r = client.post("/api/teaching/teacher-todos/state",
                    json={"todo_key": key, "action": "ignore"}, headers=auth(token))
    assert r.status_code == 403
    r = client.get("/api/teaching/teacher-todos", headers=auth(token))
    assert r.status_code == 403
    r = client.get("/api/teaching/teacher-todos")
    assert r.status_code == 401


# ---------------- 课程广播 ----------------

@pytest.fixture()
def bctx():
    return {"course_id": _get_or_make_course("教师广播测试课")}


def _other_teacher_token(client):
    import uuid
    name = "tch_" + uuid.uuid4().hex[:8]
    db = SessionLocal()
    u = User(username=name, password_hash=hash_password("test1234"),
             nickname="外来老师", role="teacher", status=1)
    db.add(u)
    db.flush()
    db.add(Teacher(user_id=u.id, name="外来老师"))
    db.commit()
    db.close()
    return login(client, name, "test1234")


def test_broadcast_flow_and_read_count(client, teacher_token, bctx):
    cid = bctx["course_id"]
    t1, u1 = _fresh_student(client)
    t2, u2 = _fresh_student(client)
    t3, _u3 = _fresh_student(client)  # 未报名，不应收到
    _enroll(u1, cid)
    _enroll(u2, cid)

    r = client.post(f"/api/courses/{cid}/broadcast",
                    json={"title": "本周提醒", "content": "请完成第三章练习"},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["recipient_count"] == 2 and out["read_count"] == 0
    bid = out["id"]

    for tok in (t1, t2):
        r = client.get("/api/notifications", headers=auth(tok))
        mine = [n for n in r.json()["items"] if n.get("broadcast_id") == bid]
        assert len(mine) == 1
        assert mine[0]["type"] == "课程广播" and mine[0]["title"] == "本周提醒"
        assert mine[0]["content"] == "请完成第三章练习"
        assert mine[0]["related_type"] == "course" and mine[0]["related_id"] == cid
    # 未报名学生没有这条广播
    r = client.get("/api/notifications", headers=auth(t3))
    assert [n for n in r.json()["items"] if n.get("broadcast_id") == bid] == []

    # 一名学生读后，已读数变 1
    r = client.get("/api/notifications", headers=auth(t1))
    nid = [n for n in r.json()["items"] if n.get("broadcast_id") == bid][0]["id"]
    r = client.put(f"/api/notifications/{nid}/read", headers=auth(t1))
    assert r.status_code == 200, r.text
    r = client.get(f"/api/courses/{cid}/broadcasts", headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    hist = [b for b in r.json()["items"] if b["id"] == bid]
    assert len(hist) == 1 and hist[0]["recipient_count"] == 2
    assert hist[0]["read_count"] == 1


def _username_of(user_id):
    db = SessionLocal()
    u = db.get(User, user_id)
    name = u.username
    db.close()
    return name


def test_broadcast_permissions(client, teacher_token, student_token, bctx):
    cid = bctx["course_id"]
    body = {"title": "越权广播", "content": "不应发出"}
    r = client.post(f"/api/courses/{cid}/broadcast", json=body,
                    headers=auth(student_token))
    assert r.status_code == 403
    other = _other_teacher_token(client)  # 非本课教师
    r = client.post(f"/api/courses/{cid}/broadcast", json=body, headers=auth(other))
    assert r.status_code == 403
    r = client.get(f"/api/courses/{cid}/broadcasts", headers=auth(other))
    assert r.status_code == 403
    r = client.get(f"/api/courses/{cid}/broadcasts", headers=auth(student_token))
    assert r.status_code == 403
    r = client.post(f"/api/courses/{cid}/broadcast", json=body)
    assert r.status_code == 401


def test_broadcast_no_students_ok(client, teacher_token):
    cid = _get_or_make_course("教师广播空课")
    r = client.post(f"/api/courses/{cid}/broadcast",
                    json={"title": "空课广播", "content": "暂无学生"},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    assert r.json()["recipient_count"] == 0
