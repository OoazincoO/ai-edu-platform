"""审计#11/#30/#15(入参)：schema 脏值约束——负价格、负周数、乱写等级、负时长、超长输入全拒。"""
from conftest import auth


def _teacher_id(client, admin_token):
    teachers = client.get("/api/admin/teachers", headers=auth(admin_token)).json()
    return teachers[0]["id"]


def _course_body(tid, **kw):
    body = {"title": "校验测试课", "category": "理论", "level": "入门",
            "is_free": False, "price": 100, "teacher_id": tid, "chapters": []}
    body.update(kw)
    return body


def test_negative_price_rejected(client, teacher_token, admin_token):
    tid = _teacher_id(client, admin_token)
    r = client.post("/api/courses", headers=auth(teacher_token),
                    json=_course_body(tid, price=-100))
    assert r.status_code == 422, r.text


def test_bad_level_and_category_rejected(client, teacher_token, admin_token):
    tid = _teacher_id(client, admin_token)
    assert client.post("/api/courses", headers=auth(teacher_token),
                       json=_course_body(tid, level="瞎写等级")).status_code == 422
    assert client.post("/api/courses", headers=auth(teacher_token),
                       json=_course_body(tid, category="瞎写类别")).status_code == 422


def test_negative_chapter_duration_rejected(client, teacher_token, admin_token):
    tid = _teacher_id(client, admin_token)
    body = _course_body(tid, chapters=[{"title": "第一章", "sort": 1, "duration_minutes": -5}])
    assert client.post("/api/courses", headers=auth(teacher_token), json=body).status_code == 422


def test_negative_weeks_and_bad_path_level_rejected(client, student_token):
    r = client.post("/api/ai/learning-path", headers=auth(student_token),
                    json={"goal": "AI 工程师", "level": "入门", "weeks": -3})
    assert r.status_code == 422, r.text
    r = client.post("/api/ai/learning-path", headers=auth(student_token),
                    json={"goal": "AI 工程师", "level": "瞎写水平", "weeks": 8})
    assert r.status_code == 422, r.text


def test_overlong_qa_question_rejected(client, student_token):
    r = client.post("/api/ai/qa", headers=auth(student_token),
                    json={"question": "问" * 2001})
    assert r.status_code == 422, r.text


def test_negative_study_minutes_rejected(client, student_token):
    # 先选一门免费课拿到学习记录，再试负数时长
    courses = client.get("/api/courses", params={"is_free": True}).json()["items"]
    cid = courses[0]["id"]
    client.post(f"/api/courses/{cid}/start", headers=auth(student_token))
    r = client.put(f"/api/courses/{cid}/progress", headers=auth(student_token),
                   json={"progress": 10, "study_minutes": -80})
    assert r.status_code == 422, r.text
