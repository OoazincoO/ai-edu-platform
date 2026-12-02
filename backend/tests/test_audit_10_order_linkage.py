"""审计#10：管理员改订单状态必须联动学习记录，且流转受白名单约束。"""
from conftest import auth


def _buy_paid_course(client, token):
    """学生下单并支付一门付费课，返回 (course_id, order_id)。"""
    items = client.get("/api/courses", params={"is_free": False}).json()["items"]
    cid = items[0]["id"]
    r = client.post(f"/api/courses/{cid}/start", headers=auth(token))
    assert r.json()["type"] == "order", r.text
    oid = r.json()["order"]["id"]
    client.post(f"/api/courses/orders/{oid}/pay", headers=auth(token))
    return cid, oid


def _my_record(client, token, cid):
    recs = client.get("/api/courses/my/learning", headers=auth(token)).json()
    return next((x for x in recs if x["course_id"] == cid), None)


def test_refund_freezes_learning(client, new_student, admin_token):
    token, uid, name = new_student
    cid, oid = _buy_paid_course(client, token)
    assert _my_record(client, token, cid) is not None
    r = client.put(f"/api/admin/orders/{oid}", headers=auth(admin_token),
                   json={"status": "已退款"})
    assert r.status_code == 200, r.text
    rec = _my_record(client, token, cid)
    assert rec is not None and rec["status"] == "已冻结"  # 记录保留但冻结
    # 冻结后不能继续推进度
    r = client.put(f"/api/courses/{cid}/progress", headers=auth(token),
                   json={"progress": 10})
    assert r.status_code == 400


def test_admin_pay_creates_learning_record(client, new_student, admin_token):
    token, uid, name = new_student
    items = client.get("/api/courses", params={"is_free": False}).json()["items"]
    cid = items[1]["id"]
    r = client.post(f"/api/courses/{cid}/start", headers=auth(token))
    oid = r.json()["order"]["id"]
    assert _my_record(client, token, cid) is None  # 未支付前没课
    r = client.put(f"/api/admin/orders/{oid}", headers=auth(admin_token),
                   json={"status": "已支付"})
    assert r.status_code == 200, r.text
    assert _my_record(client, token, cid) is not None  # 管理员确认支付后补建


def test_illegal_transitions_rejected(client, new_student, admin_token):
    token, uid, name = new_student
    cid, oid = _buy_paid_course(client, token)
    # 已支付不能直跳已取消；待支付不能直跳已退款
    r = client.put(f"/api/admin/orders/{oid}", headers=auth(admin_token),
                   json={"status": "已取消"})
    assert r.status_code == 400, r.text
    items = client.get("/api/courses", params={"is_free": False}).json()["items"]
    cid2 = items[2]["id"]
    r = client.post(f"/api/courses/{cid2}/start", headers=auth(token))
    oid2 = r.json()["order"]["id"]
    r = client.put(f"/api/admin/orders/{oid2}", headers=auth(admin_token),
                   json={"status": "已退款"})
    assert r.status_code == 400, r.text
