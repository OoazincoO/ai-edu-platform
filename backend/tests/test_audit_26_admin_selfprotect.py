"""审计#26：管理员不能把自己降权/禁用；正常改他人不受影响。"""
from conftest import auth


def _me(client, token):
    return client.get("/api/auth/me", headers=auth(token)).json()


def test_admin_cannot_demote_or_disable_self(client, admin_token):
    me = _me(client, admin_token)
    body = {"nickname": me["nickname"], "major": me["major"], "role": "student",
            "status": 1, "email": me["email"], "phone": me["phone"]}
    r = client.put(f"/api/admin/users/{me['id']}", headers=auth(admin_token), json=body)
    assert r.status_code == 400, r.text
    body["role"] = "admin"
    body["status"] = 0
    r = client.put(f"/api/admin/users/{me['id']}", headers=auth(admin_token), json=body)
    assert r.status_code == 400, r.text
    # 自己仍然是启用的管理员
    me2 = _me(client, admin_token)
    assert me2["role"] == "admin" and me2["status"] == 1


def test_admin_can_still_edit_others(client, admin_token, new_student):
    token, uid, name = new_student
    r = client.put(f"/api/admin/users/{uid}", headers=auth(admin_token),
                   json={"nickname": "改个昵称", "role": "student", "status": 1})
    assert r.status_code == 200 and r.json()["nickname"] == "改个昵称"
