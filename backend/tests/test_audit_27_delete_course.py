"""审计#27：有学习记录/订单的课程不能删（防孤儿），无关联的空课可删。"""
from conftest import auth


def test_course_with_learning_record_cannot_be_deleted(client, admin_token, student_token):
    # 种子里 student 已在学课程 1（有学习记录）
    items = client.get("/api/courses", params={"size": 100}).json()["items"]
    cid = items[0]["id"]
    r = client.delete(f"/api/courses/{cid}", headers=auth(admin_token))
    assert r.status_code == 400, r.text
    assert client.get(f"/api/courses/{cid}").status_code == 200  # 课还在


def test_empty_course_can_be_deleted(client, admin_token, teacher_token):
    tid = client.get("/api/admin/teachers", headers=auth(admin_token)).json()[0]["id"]
    r = client.post("/api/courses", headers=auth(teacher_token), json={
        "title": "待删空课", "category": "理论", "level": "入门", "is_free": True,
        "price": 0, "teacher_id": tid, "chapters": []})
    cid = r.json()["id"]
    r = client.delete(f"/api/courses/{cid}", headers=auth(admin_token))
    assert r.status_code == 200, r.text
    assert client.get(f"/api/courses/{cid}").status_code == 404
