"""登录失败限流（login_guard）回归测试。

口径：同一用户名+IP 10 分钟内失败 5 次 → 锁定 10 分钟，期间密码
正确也返回 429；登录成功清零计数；锁定只影响被锁的用户名。
"""
import pytest

from app import login_guard


@pytest.fixture(autouse=True)
def _clear_guard():
    login_guard.reset()
    yield
    login_guard.reset()


def _register(client, name):
    r = client.post("/api/auth/register", json={
        "username": name, "password": "right-pass-1", "nickname": name})
    assert r.status_code == 200


def _login(client, name, password):
    return client.post("/api/auth/login",
                       json={"username": name, "password": password})


def test_lock_after_five_failures(client):
    _register(client, "guard_user1")
    for _ in range(5):
        assert _login(client, "guard_user1", "wrong").status_code == 401
    # 第 6 次即使密码正确也应被限流拦截
    r = _login(client, "guard_user1", "right-pass-1")
    assert r.status_code == 429
    assert "锁定" in r.json()["detail"]


def test_success_clears_failures(client):
    _register(client, "guard_user2")
    for _ in range(4):
        assert _login(client, "guard_user2", "wrong").status_code == 401
    assert _login(client, "guard_user2", "right-pass-1").status_code == 200
    # 成功后计数清零：再错 4 次仍未达阈值，可以正常登录
    for _ in range(4):
        assert _login(client, "guard_user2", "wrong").status_code == 401
    assert _login(client, "guard_user2", "right-pass-1").status_code == 200


def test_lock_scoped_per_user(client):
    _register(client, "guard_user3")
    _register(client, "guard_user4")
    for _ in range(5):
        _login(client, "guard_user3", "wrong")
    assert _login(client, "guard_user3", "right-pass-1").status_code == 429
    # 锁定只针对该用户名，其他账号不受影响
    assert _login(client, "guard_user4", "right-pass-1").status_code == 200
