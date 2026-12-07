"""邮件找回密码（password_reset + mailer）回归测试。

口径：邮件未开通（未配 SMTP）时申请接口 503；已开通时申请接口永远
回防枚举的通用 200 话术，只有用户名+邮箱对上且未触发 60 秒冷却/每小时
上限才真正发码；验证码 6 位、15 分钟过期、连错 5 次作废、成功即消费；
重置成功后新密码可登录、旧密码 401、重置前签发的旧令牌立即失效。

测试不连真实邮箱：monkeypatch config 打开邮件开关，monkeypatch
mailer.send_reset_code 捕获验证码；SMTP 凭据全用假值。
"""
import time

import pytest

from app import config, login_guard, mailer, password_reset


@pytest.fixture(autouse=True)
def _clear_state():
    password_reset.reset()
    login_guard.reset()
    yield
    password_reset.reset()
    login_guard.reset()


@pytest.fixture()
def sent(monkeypatch):
    """打开邮件开关并拦截发信：返回捕获到的 [(email, code), ...] 列表。"""
    monkeypatch.setattr(config, "SMTP_USER", "sender@163.com")
    monkeypatch.setattr(config, "SMTP_PASS", "fake-client-auth-code")
    captured = []

    def _fake_send(email, code):
        captured.append((email, code))
        return True

    monkeypatch.setattr(mailer, "send_reset_code", _fake_send)
    return captured


def _register(client, name, email, password="old-pass-1"):
    r = client.post("/api/auth/register", json={
        "username": name, "password": password,
        "nickname": name, "email": email})
    assert r.status_code == 200, r.text


def _request(client, name, email):
    return client.post("/api/auth/password-reset/request",
                       json={"username": name, "email": email})


def _confirm(client, name, email, code, new_password="new-pass-1"):
    return client.post("/api/auth/password-reset/confirm", json={
        "username": name, "email": email, "code": code,
        "new_password": new_password})


def _login(client, name, password):
    return client.post("/api/auth/login",
                       json={"username": name, "password": password})


def test_request_503_when_mail_not_configured(client, monkeypatch):
    # 未配 SMTP 账号/授权码 = 功能未开通：直接 503 提示联系管理员
    monkeypatch.setattr(config, "SMTP_USER", "")
    monkeypatch.setattr(config, "SMTP_PASS", "")
    r = _request(client, "whoever", "who@163.com")
    assert r.status_code == 503
    assert "未开通" in r.json()["detail"]


def test_mismatch_returns_generic_200_and_sends_nothing(client, sent):
    _register(client, "reset_user_mm", "real@163.com")
    # 邮箱对不上：话术与成功时完全一致（防枚举），但一封都不发
    r = _request(client, "reset_user_mm", "other@163.com")
    assert r.status_code == 200
    assert "如账号与邮箱匹配" in r.json()["message"]
    assert sent == []
    # 账号不存在：同样的话术，同样不发
    r = _request(client, "reset_ghost", "real@163.com")
    assert r.status_code == 200
    assert sent == []
    # 没码可用：随便填一个码确认重置必然失败，且口径统一
    r = _confirm(client, "reset_user_mm", "real@163.com", "123456")
    assert r.status_code == 400
    assert "验证码错误或已过期" in r.json()["detail"]


def test_happy_path_and_old_token_invalidated(client, sent):
    _register(client, "reset_user_ok", "ok@163.com")
    # 重置前先登录拿一张旧令牌，重置后它必须失效（token_version +1）
    old_token = _login(client, "reset_user_ok", "old-pass-1").json()["access_token"]
    r = _request(client, "reset_user_ok", "OK@163.com")  # 邮箱大小写不敏感
    assert r.status_code == 200
    assert len(sent) == 1 and sent[0][0] == "ok@163.com"
    code = sent[0][1]
    assert len(code) == 6 and code.isdigit()
    r = _confirm(client, "reset_user_ok", "ok@163.com", code)
    assert r.status_code == 200
    assert "已重置" in r.json()["message"]
    # 新密码能登录、旧密码被拒、旧令牌调 /me 被拒
    assert _login(client, "reset_user_ok", "new-pass-1").status_code == 200
    assert _login(client, "reset_user_ok", "old-pass-1").status_code == 401
    r = client.get("/api/auth/me",
                   headers={"Authorization": f"Bearer {old_token}"})
    assert r.status_code == 401


def test_code_single_use(client, sent):
    _register(client, "reset_user_once", "once@163.com")
    _request(client, "reset_user_once", "once@163.com")
    code = sent[0][1]
    assert _confirm(client, "reset_user_once", "once@163.com", code).status_code == 200
    # 同一枚码已消费：再拿它改第二次密码必须失败
    r = _confirm(client, "reset_user_once", "once@163.com", code,
                 new_password="another-1")
    assert r.status_code == 400


def test_wrong_code_five_times_invalidates(client, sent):
    _register(client, "reset_user_try", "try@163.com")
    _request(client, "reset_user_try", "try@163.com")
    code = sent[0][1]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        r = _confirm(client, "reset_user_try", "try@163.com", wrong)
        assert r.status_code == 400
    # 错满 5 次码已作废：此时填对也进不去
    r = _confirm(client, "reset_user_try", "try@163.com", code)
    assert r.status_code == 400


def test_expired_code_rejected(client, sent):
    _register(client, "reset_user_exp", "exp@163.com")
    _request(client, "reset_user_exp", "exp@163.com")
    code = sent[0][1]
    # 直接把存储里的过期时间拨到过去，模拟 15 分钟已过
    rec = password_reset._codes["reset_user_exp"]
    rec["expires_at"] = time.monotonic() - 1
    r = _confirm(client, "reset_user_exp", "exp@163.com", code)
    assert r.status_code == 400


def test_resend_cooldown_60s(client, sent):
    _register(client, "reset_user_cd", "cd@163.com")
    assert _request(client, "reset_user_cd", "cd@163.com").status_code == 200
    assert len(sent) == 1
    # 60 秒冷却内再申请：仍回通用 200，但不重发（捕获数不变）
    assert _request(client, "reset_user_cd", "cd@163.com").status_code == 200
    assert len(sent) == 1
