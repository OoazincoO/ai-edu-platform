"""回归（线上实测）：管理页以 size=200 拉课程/职位全量列表，接口上限须 >=200，不得 422。"""
from conftest import auth


def test_admin_lists_accept_size_200(client, admin_token):
    r1 = client.get("/api/courses", params={"include_offline": True, "size": 200},
                    headers=auth(admin_token))
    assert r1.status_code == 200, r1.text
    assert r1.json()["total"] >= 9
    r2 = client.get("/api/jobs", params={"include_offline": True, "size": 200},
                    headers=auth(admin_token))
    assert r2.status_code == 200, r2.text
