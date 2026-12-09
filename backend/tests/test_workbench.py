"""学生学习工作台测试：待办聚合（my-todos）、错题本（my-wrong-questions）、
课程 kind 筛选、学习记录补齐讲师/封面字段。"""
from datetime import datetime, timedelta

import pytest

from app.database import SessionLocal
from app.models import Course, LearnRecord, Teacher, User
from tests.conftest import auth, login


def _fresh_student(client):
    import uuid
    name = "w_" + uuid.uuid4().hex[:10]
    r = client.post("/api/auth/register",
                    json={"username": name, "password": "test1234", "nickname": "学生"})
    assert r.status_code == 200, r.text
    return login(client, name, "test1234"), r.json()["id"]


@pytest.fixture()
def wctx():
    """专用课程（老师名下）+ 报名其中的全新学生，避免与其它用例互相污染。"""
    db = SessionLocal()
    tuser = db.query(User).filter(User.username == "teacher").first()
    profile = db.query(Teacher).filter(Teacher.user_id == tuser.id).first()
    c = db.query(Course).filter(Course.title == "工作台测试课").first()
    if not c:
        c = Course(title="工作台测试课", category="理论", tech_system="软件工程",
                   direction="编程基础", level="入门", kind="normal",
                   enroll_mode="open", is_free=True, price=0,
                   teacher_id=profile.id, status=1)
        db.add(c)
        db.commit()
        db.refresh(c)
    data = {"course_id": c.id, "teacher_name": profile.name}
    db.close()
    return data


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


QUESTIONS = [
    {"qtype": "single", "content": "1+1=?", "options": ["1", "2", "3"], "answer": [1], "score": 10},
    {"qtype": "single", "content": "2+2=?", "options": ["3", "4", "5"], "answer": [1], "score": 10},
    {"qtype": "judge", "content": "地球是圆的。", "options": [], "answer": [0], "score": 10},
]


def _mk_exam(client, teacher_token, course_id, title="工作台测验"):
    r = client.post("/api/teaching/exams",
                    json={"course_id": course_id, "title": title, "questions": QUESTIONS},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    return r.json()["id"], [q["id"] for q in r.json()["questions"]]


def test_my_todos_flow_ordering_and_overdue(client, teacher_token, wctx):
    cid = wctx["course_id"]
    token, uid = _fresh_student(client)
    _enroll(uid, cid)
    now = datetime.now()
    a_late = _mk_assignment(client, teacher_token, cid, "已过期作业", now - timedelta(days=1))
    a_soon = _mk_assignment(client, teacher_token, cid, "明天截止作业", now + timedelta(days=1))
    eid, _ = _mk_exam(client, teacher_token, cid)

    r = client.get("/api/teaching/my-todos", headers=auth(token))
    assert r.status_code == 200, r.text
    items = [i for i in r.json()["items"] if i["course_id"] == cid]
    assert [i["id"] for i in items] == [a_late, a_soon, eid]
    assert items[0]["overdue"] is True and items[1]["overdue"] is False
    assert items[2]["type"] == "exam" and items[2]["deadline"] is None

    # 提交一份作业后，该作业从待办消失
    r = client.post(f"/api/teaching/assignments/{a_soon}/submit",
                    json={"content": "答案"}, headers=auth(token))
    assert r.status_code == 200, r.text
    r = client.get("/api/teaching/my-todos", headers=auth(token))
    ids = [i["id"] for i in r.json()["items"] if i["course_id"] == cid]
    assert a_soon not in ids and a_late in ids


def test_my_todos_student_only_and_empty(client, teacher_token, wctx):
    r = client.get("/api/teaching/my-todos", headers=auth(teacher_token))
    assert r.status_code == 403
    r = client.get("/api/teaching/my-todos")
    assert r.status_code == 401
    token, _ = _fresh_student(client)  # 未报名任何课程
    r = client.get("/api/teaching/my-todos", headers=auth(token))
    assert r.status_code == 200 and r.json() == {"total": 0, "items": []}


def test_my_wrong_questions(client, teacher_token, wctx):
    cid = wctx["course_id"]
    token, uid = _fresh_student(client)
    _enroll(uid, cid)
    eid, qids = _mk_exam(client, teacher_token, cid, "错题本测验")
    # 第 1 题答错、第 2 题答对、第 3 题未答（也算错）
    answers = {str(qids[0]): [0], str(qids[1]): [1]}
    r = client.post(f"/api/teaching/exams/{eid}/submit",
                    json={"answers": answers}, headers=auth(token))
    assert r.status_code == 200, r.text

    r = client.get("/api/teaching/my-wrong-questions", headers=auth(token))
    assert r.status_code == 200, r.text
    mine = [i for i in r.json()["items"] if i["exam_id"] == eid]
    assert {i["question_id"] for i in mine} == {qids[0], qids[2]}
    wrong = next(i for i in mine if i["question_id"] == qids[0])
    assert wrong["my_answer"] == [0] and wrong["correct_answer"] == [1]
    assert wrong["course_id"] == cid and wrong["exam_title"] == "错题本测验"
    assert wrong["explanation"] is None  # 题目表无解析字段，如实为空
    blank = next(i for i in mine if i["question_id"] == qids[2])
    assert blank["my_answer"] == []

    r = client.get("/api/teaching/my-wrong-questions", headers=auth(teacher_token))
    assert r.status_code == 403
    token2, _ = _fresh_student(client)
    r = client.get("/api/teaching/my-wrong-questions", headers=auth(token2))
    assert r.json()["total"] == 0


def test_courses_kind_filter(client, wctx):
    db = SessionLocal()
    tuser = db.query(User).filter(User.username == "teacher").first()
    profile = db.query(Teacher).filter(Teacher.user_id == tuser.id).first()
    c = db.query(Course).filter(Course.title == "工作台实训课").first()
    if not c:
        c = Course(title="工作台实训课", category="实训", tech_system="软件工程",
                   direction="编程基础", level="进阶", kind="practice",
                   enroll_mode="open", is_free=True, price=0,
                   teacher_id=profile.id, status=1)
        db.add(c)
        db.commit()
        db.refresh(c)
    pid = c.id
    db.close()

    r = client.get("/api/courses", params={"kind": "practice", "size": 100})
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert items and all(i["kind"] == "practice" for i in items)
    assert pid in [i["id"] for i in items]
    r = client.get("/api/courses", params={"kind": "normal", "size": 100})
    assert pid not in [i["id"] for i in r.json()["items"]]


def test_my_learning_includes_teacher_and_cover(client, wctx):
    token, uid = _fresh_student(client)
    _enroll(uid, wctx["course_id"])
    r = client.get("/api/courses/my/learning", headers=auth(token))
    assert r.status_code == 200, r.text
    rec = next(x for x in r.json() if x["course_id"] == wctx["course_id"])
    assert rec["teacher_name"] == wctx["teacher_name"]
    assert "cover_url" in rec
