"""教师身份申请 + 管理员审核：学生申请 → 待审核 → 通过变教师+自动讲师档案+通知；
拒绝可再申请；重复申请/重复审核拦截；非管理员无权查看与审核。"""
from conftest import auth


def _apply(client, token, reason="有多年一线教学经验，想在平台开课"):
    return client.post("/api/auth/teacher-application", headers=auth(token),
                       json={"reason": reason})


def test_apply_success_and_pending_visible(client, new_student):
    token, uid, _ = new_student
    r = _apply(client, token)
    assert r.status_code == 200, r.text
    assert r.json()["role_apply_status"] == "pending"
    assert r.json()["role"] == "student"  # 只登记申请，角色不变
    me = client.get("/api/auth/me", headers=auth(token)).json()
    assert me["role_apply_status"] == "pending" and me["role_apply_reason"]


def test_duplicate_pending_apply_rejected(client, new_student):
    token, uid, _ = new_student
    assert _apply(client, token).status_code == 200
    r = _apply(client, token)
    assert r.status_code == 400, r.text


def test_reason_too_short_422(client, new_student):
    token, uid, _ = new_student
    r = _apply(client, token, reason="想")
    assert r.status_code == 422, r.text


def test_non_admin_cannot_list_or_review(client, new_student, admin_token):
    token, uid, _ = new_student
    assert _apply(client, token).status_code == 200
    r = client.get("/api/admin/teacher-applications", headers=auth(token))
    assert r.status_code == 403, r.text
    r = client.put(f"/api/admin/teacher-applications/{uid}/review",
                   headers=auth(token), json={"status": "通过"})
    assert r.status_code == 403, r.text


def test_approve_becomes_teacher_with_profile_and_notice(client, new_student, admin_token):
    token, uid, _ = new_student
    assert _apply(client, token).status_code == 200
    lst = client.get("/api/admin/teacher-applications", headers=auth(admin_token)).json()
    assert any(i["id"] == uid for i in lst["items"])
    r = client.put(f"/api/admin/teacher-applications/{uid}/review",
                   headers=auth(admin_token),
                   json={"status": "通过", "review_remark": "资料齐全"})
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "teacher" and r.json()["role_apply_status"] == "approved"
    # 角色即时生效（令牌不换也能读到新角色）
    me = client.get("/api/auth/me", headers=auth(token)).json()
    assert me["role"] == "teacher"
    # 自动生成了绑定该账号的讲师档案
    teachers = client.get("/api/admin/teachers", headers=auth(admin_token)).json()
    items = teachers["items"] if isinstance(teachers, dict) else teachers
    assert any(t.get("user_id") == uid for t in items)
    # 申请人收到「系统」通知且含备注
    notifs = client.get("/api/notifications", headers=auth(token)).json()["items"]
    mine = [n for n in notifs if n["title"] == "教师身份申请已通过"]
    assert mine and "资料齐全" in mine[0]["content"]
    # 已处理过的申请不能再审
    r = client.put(f"/api/admin/teacher-applications/{uid}/review",
                   headers=auth(admin_token), json={"status": "拒绝"})
    assert r.status_code == 400, r.text
    # 已是教师不能再申请
    r = _apply(client, token)
    assert r.status_code == 400, r.text


def test_reject_then_reapply(client, new_student, admin_token):
    token, uid, _ = new_student
    assert _apply(client, token).status_code == 200
    r = client.put(f"/api/admin/teacher-applications/{uid}/review",
                   headers=auth(admin_token),
                   json={"status": "拒绝", "review_remark": "请补充任教证明"})
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "student" and r.json()["role_apply_status"] == "rejected"
    notifs = client.get("/api/notifications", headers=auth(token)).json()["items"]
    assert any(n["title"] == "教师身份申请未通过" for n in notifs)
    # 拒绝后允许重新申请
    r = _apply(client, token, reason="已补充任教证明材料，重新申请")
    assert r.status_code == 200 and r.json()["role_apply_status"] == "pending"


def test_review_invalid_status_and_missing_user(client, new_student, admin_token):
    token, uid, _ = new_student
    assert _apply(client, token).status_code == 200
    r = client.put(f"/api/admin/teacher-applications/{uid}/review",
                   headers=auth(admin_token), json={"status": "待定"})
    assert r.status_code == 400, r.text
    r = client.put("/api/admin/teacher-applications/999999/review",
                   headers=auth(admin_token), json={"status": "通过"})
    assert r.status_code == 404, r.text
