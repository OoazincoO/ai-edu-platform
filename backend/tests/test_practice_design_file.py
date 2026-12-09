"""设计方案文件测试：方案阶段支持上传 .md/.pdf/Word 文件（与文本并存）。
- md 正文被 AI 检测（规则路径）读取并纳入核查；
- docx 正文可提取；.doc 老格式如实降级（意见注明未能解析正文）；
- 非法扩展名上传被拒；design_file_url 提交与回显。"""
import io
import uuid

import pytest

from app.database import SessionLocal
from app.models import Course, Teacher, User
from tests.conftest import auth, login

MD_CONTENT = (
    "# 设计方案\n主控选用 STM32F103C8T6 单片机。模块划分：主控模块、传感模块、"
    "电源模块。接口与供电：I2C 接口、UART 串口、5V 电源供电。"
    "预期指标：精度误差小于 1%，响应时间小于 100ms，功耗小于 2W。"
)


def _fresh_student(client):
    name = "f_" + uuid.uuid4().hex[:10]
    r = client.post("/api/auth/register",
                    json={"username": name, "password": "test1234", "nickname": "学生"})
    assert r.status_code == 200, r.text
    return login(client, name, "test1234"), r.json()["id"]


@pytest.fixture()
def pctx():
    db = SessionLocal()
    tuser = db.query(User).filter(User.username == "teacher").first()
    profile = db.query(Teacher).filter(Teacher.user_id == tuser.id).first()
    c = db.query(Course).filter(Course.title == "测试实训课").first()
    if not c:
        c = Course(title="测试实训课", category="实训", tech_system="软件工程",
                   direction="编程基础", level="进阶", kind="practice",
                   enroll_mode="open", is_free=True, price=0,
                   teacher_id=profile.id, status=1)
        db.add(c)
        db.commit()
        db.refresh(c)
    cid = c.id
    db.close()
    return {"course_id": cid}


def _setup_record(client, teacher_token, course_id):
    r = client.post(f"/api/courses/{course_id}/practice/projects",
                    json={"title": "文件方案项目" + uuid.uuid4().hex[:6],
                          "level": "B级", "description": "核心问题",
                          "deliverables": "设计方案、作品"},
                    headers=auth(teacher_token))
    pid = r.json()["id"]
    token, _uid = _fresh_student(client)
    client.post(f"/api/courses/{course_id}/start", headers=auth(token))
    rid = client.post(f"/api/practice/projects/{pid}/select",
                      headers=auth(token)).json()["id"]
    return token, rid


def _upload(client, token, name, content: bytes):
    return client.post("/api/uploads/practice",
                       files={"file": (name, content)}, headers=auth(token))


def test_upload_rejects_illegal_extension(client, teacher_token, pctx):
    token, _rid = _setup_record(client, teacher_token, pctx["course_id"])
    r = _upload(client, token, "evil.exe", b"MZ fake")
    assert r.status_code == 400
    r = _upload(client, token, "script.py", b"print(1)")
    assert r.status_code == 400


def test_md_file_is_read_into_design_review(client, teacher_token, pctx):
    token, rid = _setup_record(client, teacher_token, pctx["course_id"])
    r = _upload(client, token, "design.md", MD_CONTENT.encode())
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    # 文本字段只写一句摘要（不含检测关键词），完整要点都在 md 文件里
    r = client.post(f"/api/practice/records/{rid}/design",
                    json={"design_text": "方案摘要见附件文件。",
                          "design_file_url": url},
                    headers=auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["design_file_url"] == url
    # 回显带文件
    rec = client.get(f"/api/practice/my/{pctx['course_id']}",
                     headers=auth(token)).json()["record"]
    assert rec["design_file_url"] == url
    # AI 检测（规则路径）：文件正文被读取，四要点全部命中
    r = client.post(f"/api/practice/records/{rid}/design/review",
                    headers=auth(token))
    assert r.status_code == 200, r.text
    fb = r.json()["feedback"]
    assert r.json()["source"] == "rule-mock"
    assert fb["design_file"]["parsed"] is True
    assert "已读取" in fb["design_file"]["note"]
    assert all(c["ok"] for c in fb["checks"])


def test_docx_file_is_extracted(client, teacher_token, pctx):
    import docx
    token, rid = _setup_record(client, teacher_token, pctx["course_id"])
    buf = io.BytesIO()
    doc = docx.Document()
    doc.add_paragraph(MD_CONTENT)
    doc.save(buf)
    r = _upload(client, token, "design.docx", buf.getvalue())
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    client.post(f"/api/practice/records/{rid}/design",
                json={"design_text": "Word 方案见附件。", "design_file_url": url},
                headers=auth(token))
    r = client.post(f"/api/practice/records/{rid}/design/review",
                    headers=auth(token))
    fb = r.json()["feedback"]
    assert fb["design_file"]["parsed"] is True
    assert all(c["ok"] for c in fb["checks"])


def test_doc_legacy_file_degrades_honestly(client, teacher_token, pctx):
    token, rid = _setup_record(client, teacher_token, pctx["course_id"])
    # .doc 老格式：随便塞字节，平台应存档但如实注明无法解析正文
    r = _upload(client, token, "design.doc", b"\xd0\xcf\x11\xe0 legacy ole bytes")
    assert r.status_code == 200, r.text
    url = r.json()["url"]
    client.post(f"/api/practice/records/{rid}/design",
                json={"design_text": "方案正文在附件里。",
                      "design_file_url": url},
                headers=auth(token))
    r = client.post(f"/api/practice/records/{rid}/design/review",
                    headers=auth(token))
    assert r.status_code == 200, r.text
    fb = r.json()["feedback"]
    assert fb["design_file"]["parsed"] is False
    assert "未能解析正文" in fb["design_file"]["note"]
