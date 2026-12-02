"""审计#25：提醒自动生成（查列表即触发）、收藏课程更新口径修正、通知带关联可跳转。"""
from datetime import datetime, timedelta

from app.database import SessionLocal
from app.models import LearnRecord
from conftest import auth


def test_list_auto_generates_stale_reminder(client, new_student):
    token, uid, name = new_student
    # 选一门免费课后，把学习记录的更新时间回拨 10 天（直接改库模拟停滞）
    items = client.get("/api/courses", params={"is_free": True}).json()["items"]
    cid = items[0]["id"]
    client.post(f"/api/courses/{cid}/start", headers=auth(token))
    db = SessionLocal()
    try:
        rec = db.query(LearnRecord).filter(
            LearnRecord.user_id == uid, LearnRecord.course_id == cid).first()
        rec.updated_at = datetime.now() - timedelta(days=10)
        db.commit()
    finally:
        db.close()
    # 不调 /generate，只查列表 → 应自动生成停滞提醒且带课程关联
    data = client.get("/api/notifications", headers=auth(token)).json()
    stale = [n for n in data["items"] if n["type"] == "计划到期"]
    assert stale, "查列表应自动生成停滞提醒"
    assert stale[0]["related_type"] == "course" and stale[0]["related_id"] == cid


def test_favorite_course_update_rule_fires(client, teacher_token, student_token):
    # 种子：student 收藏了《机器学习导论》（讲师为 teacher 账号本人）；教师编辑该课后 updated_at 刷新
    items = client.get("/api/courses", params={"size": 100}).json()["items"]
    fav_course = next(c for c in items if c["title"] == "机器学习导论")
    detail = client.get(f"/api/courses/{fav_course['id']}",
                        headers=auth(teacher_token)).json()
    body = {"title": fav_course["title"], "category": fav_course["category"],
            "tech_system": fav_course["tech_system"], "direction": fav_course["direction"],
            "level": fav_course["level"], "is_free": fav_course["is_free"],
            "price": fav_course["price"], "intro": "更新了简介与目录说明",
            "teacher_id": fav_course["teacher_id"]}
    r = client.put(f"/api/courses/{fav_course['id']}", headers=auth(teacher_token), json=body)
    assert r.status_code == 200, r.text
    data = client.get("/api/notifications", headers=auth(student_token)).json()
    updates = [n for n in data["items"]
               if n["type"] == "课程更新" and "收藏课程更新" in n["title"]]
    assert updates, "收藏课程被编辑后应产生更新提醒（旧 created_at 口径永远不会触发）"
    assert updates[0]["related_id"] == fav_course["id"]
