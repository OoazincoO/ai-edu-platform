"""审计#29：后台用户/订单/申请列表服务端分页，返回 total 且按页切分。"""
from conftest import auth


def test_admin_lists_paginated(client, admin_token):
    # 用户：总数与种子+已注册用户一致，size=2 时只回 2 条
    r = client.get("/api/admin/users", headers=auth(admin_token),
                   params={"page": 1, "size": 2}).json()
    assert r["total"] >= 3 and len(r["items"]) == 2 and r["page"] == 1
    r2 = client.get("/api/admin/users", headers=auth(admin_token),
                    params={"page": 2, "size": 2}).json()
    assert r2["items"][0]["id"] != r["items"][0]["id"]
    # 订单/申请：结构为分页对象
    ro = client.get("/api/admin/orders", headers=auth(admin_token),
                    params={"size": 5}).json()
    assert "total" in ro and "items" in ro and len(ro["items"]) <= 5
    ra = client.get("/api/admin/applications", headers=auth(admin_token),
                    params={"size": 5}).json()
    assert "total" in ra and "items" in ra
