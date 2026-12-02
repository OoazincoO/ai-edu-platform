"""审计#13：批改落库——历史可回看（含完整结果）、教师按名下课程查看、学生不能看 records。"""
from conftest import auth

CODE = "def two_sum(nums, target):\n    seen = {}\n    for i, v in enumerate(nums):\n        if target - v in seen:\n            return [seen[target - v], i]\n        seen[v] = i\n"


def test_grade_persists_and_history_returns_result(client, new_student):
    token, uid, name = new_student
    r = client.post("/api/ai/grade", headers=auth(token),
                    json={"problem": "两数之和", "code": CODE, "language": "Python"})
    assert r.status_code == 200, r.text
    assert r.json().get("record_id")  # 已落库并回传记录 id
    hist = client.get("/api/ai/grade/history", headers=auth(token)).json()
    assert len(hist) == 1
    assert hist[0]["total"] == r.json()["total"]
    assert hist[0]["result"]["optimized_code"]  # 完整结果可回看
    # 别人的历史看不到这条
    other = client.get("/api/ai/grade/history",
                       headers=auth(client.post("/api/auth/login", json={
                           "username": "student", "password": "student123"}).json()["access_token"])).json()
    assert all(h["user_id"] != uid for h in other)


def test_teacher_records_scoped_to_own_courses(client, new_student, teacher_token, admin_token):
    token, uid, name = new_student
    # 种子课程 1 的讲师是 teacher 账号绑定的讲师（陈志远）
    courses = client.get("/api/courses", params={"size": 100}).json()["items"]
    own_course = courses[0]
    client.post("/api/ai/grade", headers=auth(token),
                json={"problem": "题", "code": CODE, "language": "Python",
                      "course_id": own_course["id"]})
    recs = client.get("/api/ai/grade/records", headers=auth(teacher_token)).json()
    assert any(r["user_id"] == uid and r["course_id"] == own_course["id"] for r in recs)
    # admin 能看全部（含未关联课程的）
    client.post("/api/ai/grade", headers=auth(token),
                json={"problem": "题2", "code": CODE, "language": "Python"})
    recs_admin = client.get("/api/ai/grade/records", headers=auth(admin_token)).json()
    assert any(r["user_id"] == uid and r["course_id"] is None for r in recs_admin)
    # 学生无权看教学侧记录
    assert client.get("/api/ai/grade/records", headers=auth(token)).status_code == 403


def test_grade_with_bad_course_404(client, new_student):
    token, uid, name = new_student
    r = client.post("/api/ai/grade", headers=auth(token),
                    json={"problem": "题", "code": CODE, "course_id": 999999})
    assert r.status_code == 404
