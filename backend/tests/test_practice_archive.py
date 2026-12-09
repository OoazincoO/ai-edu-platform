"""实训第三步「程序压缩包」测试：程序提交形式改为源码工程压缩包——
.zip 在线解析包内源码做检查、其余格式如实降级不拦截、缺压缩包时确认门控。
AI 走 conftest 的无 Key 规则降级路径。"""
import io
import uuid
import zipfile

import pytest

from app.database import SessionLocal
from app.models import Course, Teacher, User
from tests.conftest import auth, login

DESIGN_TEXT = (
    "本项目主控选用 STM32F103C8T6 单片机。系统模块划分：主控模块、传感采集模块、"
    "显示模块与电源模块。接口与供电：传感器经 I2C 接口接入，串口 UART 输出调试信息，"
    "整机由 5V 电源供电、板载稳压至 3.3V。预期指标：采样精度误差小于 1%，"
    "响应时间小于 100ms，整机功耗小于 2W。"
)
NETLIST_OK = "U1 STM32F103C8T6\nGND NET1\nVCC NET2\n"
MAIN_C = '#include <stdio.h>\nint main(void) { printf("ok"); return 0; }\n'


def _fresh_student(client):
    name = "a_" + uuid.uuid4().hex[:10]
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
    data = {"course_id": c.id}
    db.close()
    return data


def _upload(client, token, name, content: bytes):
    r = client.post("/api/uploads/practice", files={"file": (name, content)},
                    headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()["url"]


def _make_zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    return buf.getvalue()


def _to_implement(client, teacher_token, token, course_id, title):
    r = client.post(f"/api/courses/{course_id}/practice/projects",
                    json={"title": title, "level": "B级", "source_type": "社会问题",
                          "year": 2024, "description": "核心问题描述",
                          "deliverables": "设计方案、作品"},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    client.post(f"/api/courses/{course_id}/start", headers=auth(token))
    rid = client.post(f"/api/practice/projects/{pid}/select",
                      headers=auth(token)).json()["id"]
    client.post(f"/api/practice/records/{rid}/design",
                json={"design_text": DESIGN_TEXT}, headers=auth(token))
    r = client.post(f"/api/practice/records/{rid}/design/confirm", headers=auth(token))
    assert r.json()["stage"] == "implement"
    return rid


def _submit_implement(client, token, rid, archive_url=None):
    preview = _upload(client, token, "board.png", b"\x89PNG fake")
    source = _upload(client, token, "board.zip", b"PK fake")
    netlist = _upload(client, token, "board.net", NETLIST_OK.encode())
    payload = {"circuit_preview_url": preview, "circuit_source_url": source,
               "circuit_netlist_url": netlist,
               "circuit_desc": "主控板电路，STM32F103 主控，含电源与地网络"}
    if archive_url:
        payload["code_archive_url"] = archive_url
    return client.post(f"/api/practice/records/{rid}/implement",
                       json=payload, headers=auth(token))


def test_zip_archive_parsed_and_confirmable(client, teacher_token, pctx):
    token, _uid = _fresh_student(client)
    rid = _to_implement(client, teacher_token, token, pctx["course_id"], "压缩包解析项目")
    archive = _upload(client, token, "firmware.zip", _make_zip({
        "src/main.c": MAIN_C,
        "src/app.h": "#pragma once\nvoid app_init(void);\n",
        "README.txt": "工程说明",
    }))
    r = _submit_implement(client, token, rid, archive_url=archive)
    assert r.status_code == 200, r.text
    assert r.json()["code_archive_url"] == archive
    # 检测：zip 被解析，意见含包内文件清单与主文件检查结论
    r = client.post(f"/api/practice/records/{rid}/implement/review", headers=auth(token))
    assert r.status_code == 200, r.text
    fb = r.json()["feedback"]
    ca = fb["code_archive"]
    assert ca["parsed"] is True and ca["format"] == "zip"
    assert "src/main.c" in ca["files"] and "src/app.h" in ca["files"]
    assert ca["main_file"] == "src/main.c"
    assert fb["code_check"]["compile"]["status"] == "ok"
    # 确认门控放行 → final
    r = client.post(f"/api/practice/records/{rid}/implement/confirm", headers=auth(token))
    assert r.status_code == 200 and r.json()["stage"] == "final"


def test_rar_archive_degrades_but_not_blocked(client, teacher_token, pctx):
    token, _uid = _fresh_student(client)
    rid = _to_implement(client, teacher_token, token, pctx["course_id"], "压缩包降级项目")
    archive = _upload(client, token, "firmware.rar", b"Rar! fake bytes")
    r = _submit_implement(client, token, rid, archive_url=archive)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/practice/records/{rid}/implement/review", headers=auth(token))
    assert r.status_code == 200, r.text
    ca = r.json()["feedback"]["code_archive"]
    assert ca["parsed"] is False
    assert "暂不支持在线解析" in ca["note"] and "未做代码检查" in ca["note"]
    # 降级不拦截：仍可确认进入下一阶段
    r = client.post(f"/api/practice/records/{rid}/implement/confirm", headers=auth(token))
    assert r.status_code == 200 and r.json()["stage"] == "final"


def test_confirm_gate_requires_archive(client, teacher_token, pctx):
    token, _uid = _fresh_student(client)
    rid = _to_implement(client, teacher_token, token, pctx["course_id"], "压缩包门控项目")
    # 三件套+说明齐全，但无压缩包、无旧 code_text → 确认被门控
    r = _submit_implement(client, token, rid, archive_url=None)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/practice/records/{rid}/implement/confirm", headers=auth(token))
    assert r.status_code == 400
    assert "压缩包" in r.json()["detail"]
