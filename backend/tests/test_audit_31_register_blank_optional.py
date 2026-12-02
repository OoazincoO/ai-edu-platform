"""回归（线上实测）：注册选填项留空时前端传空字符串，应按未填处理，不得 422。"""
import uuid


def test_register_with_blank_optional_fields(client):
    name = "b_" + uuid.uuid4().hex[:10]
    r = client.post("/api/auth/register", json={
        "username": name, "password": "333333",
        "nickname": "", "major": "", "email": "", "phone": ""})
    assert r.status_code == 200, r.text
    # 坏邮箱（非空）仍应被拒，校验不能被放宽
    r2 = client.post("/api/auth/register", json={
        "username": "b_" + uuid.uuid4().hex[:10], "password": "test1234",
        "email": "not-an-email"})
    assert r2.status_code == 422
