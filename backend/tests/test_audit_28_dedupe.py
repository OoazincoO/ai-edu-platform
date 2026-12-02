"""审计#28：后台新建课程/讲师/职位同名判重，防连点双写。"""
from conftest import auth


def test_duplicate_create_rejected(client, admin_token, teacher_token):
    # 课程：与种子同名 → 400
    teachers = client.get("/api/admin/teachers", headers=auth(admin_token)).json()
    body = {"title": "机器学习导论", "category": "理论", "tech_system": "AI",
            "direction": "机器学习", "level": "入门", "is_free": True, "price": 0,
            "intro": "x", "teacher_id": teachers[0]["id"], "chapters": []}
    assert client.post("/api/courses", headers=auth(admin_token), json=body).status_code == 400
    # 新名可建，第二次同名 → 400
    body["title"] = "判重测试课"
    assert client.post("/api/courses", headers=auth(admin_token), json=body).status_code == 200
    assert client.post("/api/courses", headers=auth(admin_token), json=body).status_code == 400
    # 讲师：同名 → 400
    tb = {"name": "陈志远", "title": "教授", "org": "x", "bio": "y"}
    assert client.post("/api/admin/teachers", headers=auth(admin_token), json=tb).status_code == 400
    # 职位：同公司同名 → 400
    jb = {"title": "Python后端开发实习生", "company_name": "广州云启科技有限公司",
          "company_intro": "x", "category": "后端开发", "city": "广州", "salary": "x",
          "duties": "x", "requirements": "x"}
    assert client.post("/api/jobs", headers=auth(admin_token), json=jb).status_code == 400
