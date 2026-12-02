"""审计#24：社区点赞 toggle、帖子可编辑、管理员可删他人帖、普通用户不能删他人帖。"""
from conftest import auth


def test_like_edit_and_admin_delete(client, new_student, admin_token):
    token, uid, name = new_student
    r = client.post("/api/community/posts", headers=auth(token),
                    json={"title": "点赞测试帖", "content": "内容一"})
    pid = r.json()["id"]
    # 点赞 toggle：一赞一消，计数准确
    r = client.post(f"/api/community/posts/{pid}/like", headers=auth(token))
    assert r.json() == {"liked": True, "like_count": 1}
    r = client.post(f"/api/community/posts/{pid}/like", headers=auth(token))
    assert r.json() == {"liked": False, "like_count": 0}
    # 列表回填 liked_by_me / like_count
    client.post(f"/api/community/posts/{pid}/like", headers=auth(token))
    detail = client.get(f"/api/community/posts/{pid}", headers=auth(token)).json()
    assert detail["post"]["like_count"] == 1 and detail["post"]["liked_by_me"] is True
    # 编辑自己的帖子
    r = client.put(f"/api/community/posts/{pid}", headers=auth(token),
                   json={"title": "改过的标题", "content": "内容二"})
    assert r.status_code == 200 and r.json()["title"] == "改过的标题"
    # 他人（种子 student）不能编辑、不能删
    stu = client.post("/api/auth/login", json={"username": "student", "password": "student123"}).json()["access_token"]
    assert client.put(f"/api/community/posts/{pid}", headers=auth(stu),
                      json={"content": "篡改"}).status_code == 403
    assert client.delete(f"/api/community/posts/{pid}", headers=auth(stu)).status_code == 403
    # 管理员可删（治理权）
    assert client.delete(f"/api/community/posts/{pid}", headers=auth(admin_token)).status_code == 200
