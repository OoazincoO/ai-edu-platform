"""课程兑换码测试（单码+时效模式）：生成、多人兑换、重置作废旧码、
停用、过期、权限与重复兑换提示。"""
import pytest

from app.database import SessionLocal
from app.models import (Course, CourseRedemption, LearnRecord, Teacher, User)
from tests.conftest import auth

FUTURE = "2030-01-01T00:00:00"
PAST = "2020-01-01T00:00:00"




def _fresh_student(client):
    """注册一个全新学生并返回 (token, user_id)。"""
    import uuid
    from tests.conftest import login
    name = "s_" + uuid.uuid4().hex[:10]
    r = client.post("/api/auth/register",
                    json={"username": name, "password": "test1234", "nickname": "学生"})
    assert r.status_code == 200, r.text
    return login(client, name, "test1234"), r.json()["id"]


@pytest.fixture()
def rctx():
    db = SessionLocal()
    tuser = db.query(User).filter(User.username == "teacher").first()
    profile = db.query(Teacher).filter(Teacher.user_id == tuser.id).first()
    c = db.query(Course).filter(Course.title == "测试兑换实训课").first()
    if not c:
        c = Course(title="测试兑换实训课", category="实训", tech_system="软件工程",
                   direction="编程基础", level="进阶", kind="practice",
                   enroll_mode="redeem", is_free=False, price=0,
                   teacher_id=profile.id, status=1)
        db.add(c)
        db.commit()
        db.refresh(c)
    data = {"course_id": c.id, "teacher_profile_id": profile.id}
    db.close()
    return data


def _gen(client, teacher_token, course_id, expires=FUTURE):
    body = {} if expires is None else {"expires_at": expires}
    r = client.post(f"/api/courses/{course_id}/redeem-code", json=body,
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    return r.json()["code"]


def test_create_course_enroll_modes(client, teacher_token, rctx):
    # 建课三选一：redeem 归一为 is_free=False/price=0（即使传了价格）
    r = client.post("/api/courses",
                    json={"title": "兑换模式建课校验", "category": "实训",
                          "level": "进阶", "kind": "practice",
                          "enroll_mode": "redeem", "is_free": False, "price": 500,
                          "teacher_id": rctx["teacher_profile_id"]},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["enroll_mode"] == "redeem" and body["is_free"] is False and body["price"] == 0
    # paid 模式价格必须 >0
    r = client.post("/api/courses",
                    json={"title": "收费模式无价校验", "category": "理论",
                          "enroll_mode": "paid", "price": 0,
                          "teacher_id": rctx["teacher_profile_id"]},
                    headers=auth(teacher_token))
    assert r.status_code == 400


def test_redeem_flow_multiple_students(client, teacher_token, rctx):
    code = _gen(client, teacher_token, rctx["course_id"])
    assert len(code) == 10
    token_a, uid_a = _fresh_student(client)
    token_b, uid_b = _fresh_student(client)
    # 同一码多名学生都能兑换
    for token in (token_a, token_b):
        r = client.post("/api/courses/redeem", json={"code": code}, headers=auth(token))
        assert r.status_code == 200, r.text
        assert r.json()["already_enrolled"] is False
    db = SessionLocal()
    for uid in (uid_a, uid_b):
        assert db.query(LearnRecord).filter(
            LearnRecord.user_id == uid,
            LearnRecord.course_id == rctx["course_id"]).first()
    reds = db.query(CourseRedemption).filter(
        CourseRedemption.course_id == rctx["course_id"]).all()
    assert len(reds) >= 2
    db.close()
    # 同一学生重复兑换 → 友好提示
    r = client.post("/api/courses/redeem", json={"code": code}, headers=auth(token_a))
    assert r.status_code == 200 and r.json()["already_enrolled"] is True
    # 老师能看到兑换名单
    r = client.get(f"/api/courses/{rctx['course_id']}/redeem-code",
                   headers=auth(teacher_token))
    assert r.status_code == 200
    assert r.json()["current"]["code"] == code
    assert r.json()["total_redeemed"] >= 2


def test_student_cannot_generate(client, student_token, rctx):
    r = client.post(f"/api/courses/{rctx['course_id']}/redeem-code",
                    json={"expires_at": FUTURE}, headers=auth(student_token))
    assert r.status_code == 403


def test_reset_invalidates_old_code(client, teacher_token, rctx):
    old = _gen(client, teacher_token, rctx["course_id"])
    new = _gen(client, teacher_token, rctx["course_id"])
    assert old != new
    token, _uid = _fresh_student(client)
    r = client.post("/api/courses/redeem", json={"code": old}, headers=auth(token))
    assert r.status_code == 400 and "替代" in r.json()["detail"]
    r = client.post("/api/courses/redeem", json={"code": new}, headers=auth(token))
    assert r.status_code == 200


def test_disable_and_expire(client, teacher_token, rctx):
    code = _gen(client, teacher_token, rctx["course_id"])
    r = client.post(f"/api/courses/{rctx['course_id']}/redeem-code/disable",
                    headers=auth(teacher_token))
    assert r.status_code == 200 and r.json()["status"] == "disabled"
    token, _uid = _fresh_student(client)
    r = client.post("/api/courses/redeem", json={"code": code}, headers=auth(token))
    assert r.status_code == 400 and "停用" in r.json()["detail"]
    # 过期码被拒
    expired = _gen(client, teacher_token, rctx["course_id"], expires=PAST)
    r = client.post("/api/courses/redeem", json={"code": expired}, headers=auth(token))
    assert r.status_code == 400 and "过期" in r.json()["detail"]
    # 不存在的码
    r = client.post("/api/courses/redeem", json={"code": "ZZZZZZZZZZ"}, headers=auth(token))
    assert r.status_code == 400 and "不存在" in r.json()["detail"]
