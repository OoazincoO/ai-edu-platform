"""审计#2：refresh 滑动续期——有效令牌可换新；改密后的旧令牌不给续期。"""
from conftest import auth, login


def test_refresh_issues_working_token(client, new_student):
    token, uid, name = new_student
    r = client.post("/api/auth/refresh", headers=auth(token))
    assert r.status_code == 200, r.text
    new_token = r.json()["access_token"]
    assert client.get("/api/auth/me", headers=auth(new_token)).status_code == 200


def test_refresh_rejected_after_password_change(client, new_student):
    token, uid, name = new_student
    client.put("/api/auth/password", headers=auth(token),
               json={"old_password": "test1234", "new_password": "test5678"})
    # 改密后旧令牌 tv 已过期，续期必须被拒
    assert client.post("/api/auth/refresh", headers=auth(token)).status_code == 401
