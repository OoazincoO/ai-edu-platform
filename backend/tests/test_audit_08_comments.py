"""审计#8：未选课不能评论；一人一评，再评为更新且评分按一票计算。"""
from conftest import auth


def test_comment_requires_enrollment_and_one_per_user(client, new_student):
    token, uid, name = new_student
    items = client.get("/api/courses", params={"is_free": True}).json()["items"]
    cid = items[0]["id"]
    # 未选课评论 → 400
    r = client.post(f"/api/courses/{cid}/comments", headers=auth(token),
                    json={"rating": 1, "content": "恶意差评"})
    assert r.status_code == 400, r.text
    # 选课后可评论
    client.post(f"/api/courses/{cid}/start", headers=auth(token))
    r = client.post(f"/api/courses/{cid}/comments", headers=auth(token),
                    json={"rating": 2, "content": "一般"})
    assert r.status_code == 200, r.text
    first_id = r.json()["id"]
    # 再次评论 → 更新同一条，不新增
    r = client.post(f"/api/courses/{cid}/comments", headers=auth(token),
                    json={"rating": 5, "content": "改好了，五星"})
    assert r.status_code == 200 and r.json()["id"] == first_id
    detail = client.get(f"/api/courses/{cid}").json()
    mine = [c for c in detail["comments"] if c["user_id"] == uid]
    assert len(mine) == 1 and mine[0]["rating"] == 5
