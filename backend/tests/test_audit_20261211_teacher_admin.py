"""2026-12-11 教师/管理员全流程走查回归测试。

覆盖走查中发现的两个课程详情问题：
1. teacher.user_id 未下发，前端无法识别本课讲师，教师工具/广播入口不显示；
2. 课程下架后详情仍可凭直达链接公开访问，与上下架治理口径不一致。
"""
import uuid

from app.database import SessionLocal
from app.models import Teacher, User
from tests.conftest import auth, login


def _teacher_course(client, teacher_token):
    db = SessionLocal()
    teacher_user = db.query(User).filter(User.username == "teacher").first()
    profile = db.query(Teacher).filter(
        Teacher.user_id == teacher_user.id).first()
    teacher_user_id = teacher_user.id
    profile_id = profile.id
    db.close()

    title = "走查回归课-" + uuid.uuid4().hex[:8]
    r = client.post("/api/courses", headers=auth(teacher_token), json={
        "title": title,
        "category": "理论",
        "level": "入门",
        "kind": "normal",
        "enroll_mode": "open",
        "is_free": True,
        "price": 0,
        "teacher_id": profile_id,
        "chapters": [{
            "title": "第一章",
            "sort": 1,
            "duration_minutes": 10,
            "video_url": "https://example.invalid/audit.mp4",
            "doc_url": "https://example.invalid/audit.html",
        }],
    })
    assert r.status_code == 200, r.text
    return r.json()["id"], teacher_user_id


def _fresh_student(client):
    name = "audit_" + uuid.uuid4().hex[:10]
    r = client.post("/api/auth/register", json={
        "username": name,
        "password": "test1234",
        "nickname": "走查学生",
    })
    assert r.status_code == 200, r.text
    return login(client, name, "test1234"), r.json()["id"]


def test_course_detail_includes_teacher_user_id(client, teacher_token):
    course_id, teacher_user_id = _teacher_course(client, teacher_token)

    r = client.get(f"/api/courses/{course_id}", headers=auth(teacher_token))

    assert r.status_code == 200, r.text
    assert r.json()["teacher"]["user_id"] == teacher_user_id


def test_offline_course_detail_visibility(
        client, admin_token, teacher_token):
    course_id, _ = _teacher_course(client, teacher_token)
    enrolled_token, _ = _fresh_student(client)
    outsider_token, _ = _fresh_student(client)

    r = client.post(f"/api/courses/{course_id}/start",
                    headers=auth(enrolled_token))
    assert r.status_code == 200, r.text

    r = client.put(f"/api/admin/courses/{course_id}/shelf",
                   headers=auth(admin_token), json={"status": 0})
    assert r.status_code == 200, r.text
    try:
        # 未登录与未报名学生不能凭直达链接查看下架课程。
        assert client.get(f"/api/courses/{course_id}").status_code == 404
        assert client.get(
            f"/api/courses/{course_id}",
            headers=auth(outsider_token)).status_code == 404

        # 已报名学生、本课讲师与管理员仍可查看，便于继续学习和治理。
        for token in (enrolled_token, teacher_token, admin_token):
            r = client.get(f"/api/courses/{course_id}", headers=auth(token))
            assert r.status_code == 200, r.text
            assert r.json()["course"]["status"] == 0

        # 公开课程列表不收录下架课程。
        r = client.get("/api/courses", params={"size": 200})
        assert r.status_code == 200, r.text
        assert course_id not in {c["id"] for c in r.json()["items"]}
    finally:
        r = client.put(f"/api/admin/courses/{course_id}/shelf",
                       headers=auth(admin_token), json={"status": 1})
        assert r.status_code == 200, r.text
