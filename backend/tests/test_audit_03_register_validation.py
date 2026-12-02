"""审计#3：注册零校验修复——空/短密码、坏邮箱应被拒（422），合规注册正常。"""
import uuid


def _reg(client, **kw):
    body = {"username": "v_" + uuid.uuid4().hex[:10], "password": "test1234"}
    body.update(kw)
    return client.post("/api/auth/register", json=body)


def test_empty_and_short_password_rejected(client):
    assert _reg(client, password="").status_code == 422
    assert _reg(client, password="1").status_code == 422
    assert _reg(client, password="12345").status_code == 422


def test_bad_email_rejected_good_email_ok(client):
    assert _reg(client, email="not-an-email").status_code == 422
    assert _reg(client, email="a@b.com").status_code == 200
    assert _reg(client).status_code == 200  # 不填邮箱也可以


def test_short_new_password_rejected_on_change(client, new_student):
    from conftest import auth
    token, uid, name = new_student
    r = client.put("/api/auth/password", headers=auth(token),
                   json={"old_password": "test1234", "new_password": "123"})
    assert r.status_code == 422
