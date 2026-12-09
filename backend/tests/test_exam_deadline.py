"""考试截止时间（deadline）全链路测试：建卷回读、截止 enforcement、
学生待办排序纳入、教师待办临近截止纳入。"""
from datetime import datetime, timedelta

import pytest

from app.database import SessionLocal
from app.models import Course, LearnRecord, Teacher, User
from tests.conftest import auth, login

QUESTIONS = [
    {"qtype": "single", "content": "1+1=?", "options": ["1", "2", "3"],
     "answer": [1], "score": 10},
    {"qtype": "judge", "content": "地球是圆的。", "options": [],
     "answer": [0], "score": 10},
]


def _fresh_student(client):
    import uuid
    name = "ed_" + uuid.uuid4().hex[:10]
    r = client.post("/api/auth/register",
                    json={"username": name, "password": "test1234", "nickname": "学生"})
    assert r.status_code == 200, r.text
    return login(client, name, "test1234"), r.json()["id"]


@pytest.fixture()
def ectx():
    """专用课程（teacher 名下），避免与其它用例互相污染。"""
    db = SessionLocal()
    tuser = db.query(User).filter(User.username == "teacher").first()
    profile = db.query(Teacher).filter(Teacher.user_id == tuser.id).first()
    c = db.query(Course).filter(Course.title == "考试截止测试课").first()
    if not c:
        c = Course(title="考试截止测试课", category="理论", tech_system="软件工程",
                   direction="编程基础", level="入门", kind="normal",
                   enroll_mode="open", is_free=True, price=0,
                   teacher_id=profile.id, status=1)
        db.add(c)
        db.commit()
        db.refresh(c)
    cid = c.id
    db.close()
    return {"course_id": cid}


def _enroll(user_id, course_id):
    db = SessionLocal()
    if not db.query(LearnRecord).filter(
            LearnRecord.user_id == user_id, LearnRecord.course_id == course_id).first():
        db.add(LearnRecord(user_id=user_id, course_id=course_id))
        db.commit()
    db.close()


def _mk_exam(client, teacher_token, course_id, title, deadline=None):
    body = {"course_id": course_id, "title": title, "questions": QUESTIONS}
    if deadline is not None:
        body["deadline"] = deadline.isoformat()
    r = client.post("/api/teaching/exams", json=body, headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    return r.json()


def test_create_exam_with_deadline_roundtrip(client, teacher_token, ectx):
    cid = ectx["course_id"]
    future = datetime.now() + timedelta(days=2)
    created = _mk_exam(client, teacher_token, cid, "带截止考试", future)
    eid = created["id"]
    got = datetime.fromisoformat(created["deadline"])
    assert abs((got - future).total_seconds()) < 2
    # 列表与详情都下发 deadline
    r = client.get("/api/teaching/exams", params={"course_id": cid},
                   headers=auth(teacher_token))
    item = next(i for i in r.json()["items"] if i["id"] == eid)
    assert item["deadline"] == created["deadline"]
    r = client.get(f"/api/teaching/exams/{eid}", headers=auth(teacher_token))
    assert r.json()["deadline"] == created["deadline"]
    # 不带 deadline 的考试仍为 None（不限期）
    plain = _mk_exam(client, teacher_token, cid, "不限期考试")
    assert plain["deadline"] is None
    # 编辑可改 deadline
    later = datetime.now() + timedelta(days=5)
    r = client.put(f"/api/teaching/exams/{eid}",
                   json={"course_id": cid, "title": "带截止考试",
                         "deadline": later.isoformat(), "questions": QUESTIONS},
                   headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    got = datetime.fromisoformat(r.json()["deadline"])
    assert abs((got - later).total_seconds()) < 2


def test_expired_exam_blocks_entry_and_submit_but_review_ok(client, teacher_token, ectx):
    cid = ectx["course_id"]
    future = datetime.now() + timedelta(days=1)
    created = _mk_exam(client, teacher_token, cid, "先考后过期考试", future)
    eid = created["id"]
    qids = [q["id"] for q in created["questions"]]

    # 学生 A 在截止前正常交卷
    tok_a, uid_a = _fresh_student(client)
    _enroll(uid_a, cid)
    answers = {str(qids[0]): [1], str(qids[1]): [0]}
    r = client.post(f"/api/teaching/exams/{eid}/submit",
                    json={"answers": answers}, headers=auth(tok_a))
    assert r.status_code == 200, r.text

    # 教师把 deadline 改到过去
    past = datetime.now() - timedelta(hours=1)
    r = client.put(f"/api/teaching/exams/{eid}",
                   json={"course_id": cid, "title": "先考后过期考试",
                         "deadline": past.isoformat(), "questions": QUESTIONS},
                   headers=auth(teacher_token))
    assert r.status_code == 200, r.text

    # 已交卷学生 A：进入（复盘）与 my-result 不受影响
    r = client.get(f"/api/teaching/exams/{eid}", headers=auth(tok_a))
    assert r.status_code == 200, r.text
    assert r.json()["attempted"] is True
    r = client.get(f"/api/teaching/exams/{eid}/my-result", headers=auth(tok_a))
    assert r.status_code == 200 and r.json()["score"] == 20

    # 未交卷学生 B：进入被拒、交卷被拒，错误均为「考试已截止」
    tok_b, uid_b = _fresh_student(client)
    _enroll(uid_b, cid)
    r = client.get(f"/api/teaching/exams/{eid}", headers=auth(tok_b))
    assert r.status_code == 403 and r.json()["detail"] == "考试已截止"
    r = client.post(f"/api/teaching/exams/{eid}/submit",
                    json={"answers": answers}, headers=auth(tok_b))
    assert r.status_code == 403 and r.json()["detail"] == "考试已截止"

    # 教师查看成绩不受影响
    r = client.get(f"/api/teaching/exams/{eid}/attempts", headers=auth(teacher_token))
    assert r.status_code == 200 and r.json()["total"] == 1


def test_my_todos_exam_deadline_ordering(client, teacher_token, ectx):
    cid = ectx["course_id"]
    token, uid = _fresh_student(client)
    _enroll(uid, cid)
    now = datetime.now()
    a_far = client.post("/api/teaching/assignments",
                        json={"course_id": cid, "title": "三天后作业",
                              "content": "完成练习",
                              "deadline": (now + timedelta(days=3)).isoformat()},
                        headers=auth(teacher_token))
    assert a_far.status_code == 200, a_far.text
    e_past = _mk_exam(client, teacher_token, cid, "已截止考试", now - timedelta(hours=2))
    e_soon = _mk_exam(client, teacher_token, cid, "明天截止考试", now + timedelta(days=1))
    e_open = _mk_exam(client, teacher_token, cid, "不限期考试")

    r = client.get("/api/teaching/my-todos", headers=auth(token))
    assert r.status_code == 200, r.text
    # 同课还有其它用例建的条目，只取本用例四条看相对顺序
    mine = [("exam", e_past["id"]), ("exam", e_soon["id"]),
            ("assignment", a_far.json()["id"]), ("exam", e_open["id"])]
    items = [i for i in r.json()["items"]
             if i["course_id"] == cid and (i["type"], i["id"]) in mine]
    # 有截止的按时间升序（已截止考试最前），无截止的排最后
    assert [(i["type"], i["id"]) for i in items] == mine
    assert items[0]["type"] == "exam" and items[0]["overdue"] is True
    assert items[1]["type"] == "exam" and items[1]["overdue"] is False
    assert items[1]["deadline"] is not None
    assert items[3]["deadline"] is None


def test_teacher_todos_deadline_includes_exam(client, teacher_token, ectx):
    cid = ectx["course_id"]
    soon = _mk_exam(client, teacher_token, cid, "两天后截止考试",
                    datetime.now() + timedelta(days=2))
    far = _mk_exam(client, teacher_token, cid, "十天后截止考试",
                   datetime.now() + timedelta(days=10))
    r = client.get("/api/teaching/teacher-todos", headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    deadlines = [i for i in r.json()["items"]
                 if i["type"] == "deadline" and i["course_id"] == cid]
    keys = {i["todo_key"] for i in deadlines}
    assert f"deadline:exam:{soon['id']}" in keys
    assert f"deadline:exam:{far['id']}" not in keys  # 超出 72 小时窗口不收
    hit = next(i for i in deadlines if i["todo_key"] == f"deadline:exam:{soon['id']}")
    assert "两天后截止考试" in hit["title"] and hit["deadline"] is not None
