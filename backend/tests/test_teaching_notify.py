"""新作业/新考试发布通知：参加课程的学生收到站内通知，草稿不通知，
草稿转发布时补通知；通知带 related 跳转信息（assignment/exam + 课程 id）。"""
from conftest import auth

from app.database import SessionLocal
from app.models import Notification


def _notifs_for(uid, title_part):
    db = SessionLocal()
    try:
        return db.query(Notification).filter(
            Notification.user_id == uid,
            Notification.title.like(f"%{title_part}%")).all()
    finally:
        db.close()


def _student_uid(client, student_token):
    return client.get("/api/auth/me", headers=auth(student_token)).json()["id"]


def test_published_assignment_notifies_enrolled_student(client, teacher_token, student_token):
    uid = _student_uid(client, student_token)
    r = client.post("/api/teaching/assignments", headers=auth(teacher_token), json={
        "course_id": 1, "title": "通知测试作业", "content": "x", "status": 0})
    assert r.status_code == 200, r.text
    assert _notifs_for(uid, "通知测试作业") == []  # 草稿不通知
    aid = r.json()["id"]
    r = client.put(f"/api/teaching/assignments/{aid}", headers=auth(teacher_token), json={
        "course_id": 1, "title": "通知测试作业", "content": "x", "status": 1})
    assert r.status_code == 200, r.text
    ns = _notifs_for(uid, "通知测试作业")
    assert len(ns) == 1
    assert ns[0].related_type == "assignment" and ns[0].related_id == 1
    assert ns[0].is_read is False


def test_published_exam_notifies_enrolled_student(client, teacher_token, student_token):
    uid = _student_uid(client, student_token)
    q = [{"qtype": "judge", "content": "地球是圆的", "options": ["正确", "错误"],
          "answer": [0], "score": 10}]
    r = client.post("/api/teaching/exams", headers=auth(teacher_token), json={
        "course_id": 1, "title": "通知测试考试", "description": "", "duration_minutes": 10,
        "status": 1, "questions": q})
    assert r.status_code == 200, r.text
    ns = _notifs_for(uid, "通知测试考试")
    assert len(ns) == 1
    assert ns[0].related_type == "exam" and ns[0].related_id == 1
