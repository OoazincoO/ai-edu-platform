"""审计#19：学员名单接口——教师看本人课程学员、admin 可看、学生无权。"""
from conftest import auth


def test_learners_endpoint(client, teacher_token, admin_token, student_token):
    items = client.get("/api/courses", params={"size": 100}).json()["items"]
    cid = items[0]["id"]  # 种子课程 1：讲师为 teacher 账号，且 student 已在学
    r = client.get(f"/api/courses/{cid}/learners", headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["total"] >= 1
    assert any(i["username"] == "student" for i in data["items"])
    assert client.get(f"/api/courses/{cid}/learners",
                      headers=auth(admin_token)).status_code == 200
    assert client.get(f"/api/courses/{cid}/learners",
                      headers=auth(student_token)).status_code == 403
    assert client.get("/api/courses/999999/learners",
                      headers=auth(admin_token)).status_code == 404
