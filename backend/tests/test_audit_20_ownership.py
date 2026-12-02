"""审计#20：教师归属——不能改他人课程/不能换讲师/不能改他人职位；可审核投递到自己职位的申请。"""
from conftest import auth


def _teachers(client, admin_token):
    return client.get("/api/admin/teachers", headers=auth(admin_token)).json()


def test_teacher_cannot_edit_others_course_or_swap_teacher(client, teacher_token, admin_token):
    teachers = _teachers(client, admin_token)
    other_teacher = teachers[1]  # 林晓梅，非 teacher 账号绑定讲师
    items = client.get("/api/courses", params={"size": 100, "include_offline": True},
                       headers=auth(admin_token)).json()["items"]
    others_course = next(c for c in items if c["teacher_id"] == other_teacher["id"])
    body = {"title": others_course["title"], "category": others_course["category"],
            "level": others_course["level"], "is_free": others_course["is_free"],
            "price": others_course["price"], "teacher_id": other_teacher["id"]}
    r = client.put(f"/api/courses/{others_course['id']}", headers=auth(teacher_token), json=body)
    assert r.status_code == 403, r.text  # 改别人的课被拒
    # 改自己的课但想把讲师换成别人 → 403
    own = next(c for c in items if c["teacher_id"] == teachers[0]["id"])
    body2 = dict(body, title=own["title"], category=own["category"], level=own["level"],
                 is_free=own["is_free"], price=own["price"], teacher_id=other_teacher["id"])
    r = client.put(f"/api/courses/{own['id']}", headers=auth(teacher_token), json=body2)
    assert r.status_code == 403, r.text
    # admin 改同一门课不受限
    r = client.put(f"/api/courses/{others_course['id']}", headers=auth(admin_token), json=body)
    assert r.status_code == 200, r.text


def test_teacher_job_ownership_and_application_scope(client, teacher_token, admin_token, new_student):
    token, uid, name = new_student
    # teacher 发布一个职位（归属自己）
    r = client.post("/api/jobs", headers=auth(teacher_token), json={
        "title": "教师自有职位", "company_name": "测试公司", "category": "后端开发"})
    assert r.status_code == 200, r.text
    my_job = r.json()["id"]
    # admin 发布的职位不归 teacher
    r = client.post("/api/jobs", headers=auth(admin_token), json={
        "title": "管理员职位", "company_name": "另一家公司", "category": "后端开发"})
    admin_job = r.json()["id"]
    r = client.put(f"/api/jobs/{admin_job}", headers=auth(teacher_token), json={
        "title": "管理员职位", "company_name": "另一家公司", "category": "后端开发"})
    assert r.status_code == 403, r.text  # 改别人的职位被拒
    # 学生投递 teacher 的职位 → teacher 能在审核列表看到并审核
    r = client.post(f"/api/jobs/{my_job}/apply", headers=auth(token),
                    json={"resume_text": "我的简历"})
    assert r.status_code == 200, r.text
    app_id = r.json()["id"]
    apps = client.get("/api/admin/applications", headers=auth(teacher_token),
                      params={"size": 100}).json()["items"]
    assert any(a["id"] == app_id for a in apps)
    r = client.put(f"/api/admin/applications/{app_id}/review", headers=auth(teacher_token),
                   json={"status": "待定", "review_remark": "再看看"})
    assert r.status_code == 200, r.text
    # 投递到 admin 职位的申请，teacher 审核应 403
    client.post(f"/api/jobs/{admin_job}/apply", headers=auth(token),
                json={"resume_text": "简历二"})
    apps_admin = client.get("/api/admin/applications", headers=auth(admin_token),
                            params={"size": 100}).json()["items"]
    other_app = next(a for a in apps_admin if a["job_id"] == admin_job and a["user_id"] == uid)
    r = client.put(f"/api/admin/applications/{other_app['id']}/review",
                   headers=auth(teacher_token), json={"status": "通过"})
    assert r.status_code == 403, r.text
