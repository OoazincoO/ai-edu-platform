"""课程封面上传（2026-12-04 新增）：权限、格式校验与上传后可访问。"""
from conftest import auth

# 一张最小的“图片”内容：接口只校验扩展名与大小，不解析图片内容
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"0" * 128


def test_student_cannot_upload_cover(client, student_token):
    """学生无课程维护权限，上传应被 403 拒绝。"""
    res = client.post("/api/upload/cover", headers=auth(student_token),
                      files={"file": ("cover.png", PNG_BYTES, "image/png")})
    assert res.status_code == 403


def test_upload_requires_login(client):
    """未登录上传应被 401 拒绝。"""
    res = client.post("/api/upload/cover",
                      files={"file": ("cover.png", PNG_BYTES, "image/png")})
    assert res.status_code == 401


def test_teacher_upload_cover_and_fetch(client, teacher_token):
    """教师上传成功返回 /api/uploads 地址，且该地址能取回文件内容。"""
    res = client.post("/api/upload/cover", headers=auth(teacher_token),
                      files={"file": ("cover.png", PNG_BYTES, "image/png")})
    assert res.status_code == 200
    url = res.json()["url"]
    assert url.startswith("/api/uploads/covers/") and url.endswith(".png")
    got = client.get(url)
    assert got.status_code == 200
    assert got.content == PNG_BYTES


def test_upload_rejects_bad_extension(client, teacher_token):
    """非图片扩展名应被 400 拒绝。"""
    res = client.post("/api/upload/cover", headers=auth(teacher_token),
                      files={"file": ("evil.txt", b"hello", "text/plain")})
    assert res.status_code == 400
