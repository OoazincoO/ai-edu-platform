"""审计#22：被拒后可改简历重新投递；待审核可改简历；终态不可直接改简历、不可重复投。"""
from conftest import auth


def _apply(client, token, job_id, resume="简历 v1"):
    r = client.post(f"/api/jobs/{job_id}/apply", headers=auth(token),
                    json={"resume_text": resume})
    assert r.status_code == 200, r.text
    return r.json()


def test_rejected_can_reapply_and_pending_can_edit_resume(client, new_student, admin_token):
    token, uid, name = new_student
    jobs = client.get("/api/jobs", params={"size": 50}).json()["items"]
    job_id = jobs[0]["id"]
    app = _apply(client, token, job_id)
    # 待审核时可改简历
    r = client.put(f"/api/jobs/applications/{app['id']}/resume", headers=auth(token),
                   json={"resume_text": "简历 v2"})
    assert r.status_code == 200 and r.json()["resume_text"] == "简历 v2"
    # 重复投递（未被拒）仍被拒
    r = client.post(f"/api/jobs/{job_id}/apply", headers=auth(token),
                    json={"resume_text": "简历 v3"})
    assert r.status_code == 400
    # 管理员拒绝后：不能直接改简历，但可以重新投递（覆盖重置为待审核）
    client.put(f"/api/admin/applications/{app['id']}/review", headers=auth(admin_token),
               json={"status": "拒绝", "review_remark": "经验不足"})
    r = client.put(f"/api/jobs/applications/{app['id']}/resume", headers=auth(token),
                   json={"resume_text": "简历 v3"})
    assert r.status_code == 400
    r = client.post(f"/api/jobs/{job_id}/apply", headers=auth(token),
                    json={"resume_text": "改进后的简历"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "待审核" and r.json()["resume_text"] == "改进后的简历"
    assert r.json()["id"] == app["id"]  # 同一条记录被重置，没有撞唯一约束
