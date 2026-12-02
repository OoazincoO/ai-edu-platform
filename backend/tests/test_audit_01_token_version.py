"""审计#1：改密/管理员重置后，旧 token 必须失效。"""
from conftest import auth, login


def test_old_token_rejected_after_password_change(client, new_student):
    token, uid, name = new_student
    assert client.get("/api/auth/me", headers=auth(token)).status_code == 200
    r = client.put("/api/auth/password", headers=auth(token),
                   json={"old_password": "test1234", "new_password": "test5678"})
    assert r.status_code == 200, r.text
    # 旧令牌应被拒
    assert client.get("/api/auth/me", headers=auth(token)).status_code == 401
    # 新密码可正常登录
    login(client, name, "test5678")


def test_old_token_rejected_after_admin_reset(client, new_student, admin_token):
    token, uid, name = new_student
    r = client.post(f"/api/admin/users/{uid}/reset-password", headers=auth(admin_token),
                    json={"new_password": "reset1234"})
    assert r.status_code == 200, r.text
    assert client.get("/api/auth/me", headers=auth(token)).status_code == 401
    login(client, name, "reset1234")
