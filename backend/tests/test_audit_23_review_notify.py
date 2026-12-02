"""审计#23：审核结论通知申请人（带职位关联）；通过/拒绝终审后不能改判。"""
from conftest import auth


def test_review_notifies_and_final_state_locks(client, new_student, admin_token):
    token, uid, name = new_student
    jobs = client.get("/api/jobs", params={"size": 50}).json()["items"]
    job = jobs[1]
    r = client.post(f"/api/jobs/{job['id']}/apply", headers=auth(token),
                    json={"resume_text": "简历"})
    app_id = r.json()["id"]
    # 审核通过 → 学生收到一条「就业」通知且关联到该职位
    r = client.put(f"/api/admin/applications/{app_id}/review", headers=auth(admin_token),
                   json={"status": "通过", "review_remark": "不错"})
    assert r.status_code == 200, r.text
    notifs = client.get("/api/notifications", headers=auth(token)).json()["items"]
    mine = [n for n in notifs if n["type"] == "就业"]
    assert mine and mine[0]["related_type"] == "job" and mine[0]["related_id"] == job["id"]
    assert "通过" in mine[0]["content"]
    # 终审后改判 → 400
    r = client.put(f"/api/admin/applications/{app_id}/review", headers=auth(admin_token),
                   json={"status": "拒绝"})
    assert r.status_code == 400, r.text
