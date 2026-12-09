"""实训阶段回退测试：学生主动返回上一步修改——implement→design /
final→implement 各回退一阶、目标阶段确认时间清空、后续内容保留、
进度按实际状态写回；design 与 done 阶段拒绝回退；他人记录越权 404。"""
import uuid

import pytest

from app.database import SessionLocal
from app.models import Course, LearnRecord, Teacher, User
from tests.conftest import auth, login

DESIGN_TEXT = (
    "本项目主控选用 STM32F103C8T6 单片机。系统模块划分：主控模块、传感采集模块、"
    "显示模块与电源模块。接口与供电：传感器经 I2C 接口接入，串口 UART 输出调试信息，"
    "整机由 5V 电源供电、板载稳压至 3.3V。预期指标：采样精度误差小于 1%，"
    "响应时间小于 100ms，整机功耗小于 2W。"
)
NETLIST_OK = "U1 STM32F103C8T6\nGND NET1\nVCC NET2\n"


def _fresh_student(client):
    name = "r_" + uuid.uuid4().hex[:10]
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


def _progress(course_id, uid):
    db = SessionLocal()
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == uid, LearnRecord.course_id == course_id).first()
    p = rec.progress
    db.close()
    return p


def _start_record(client, teacher_token, token, course_id, title):
    r = client.post(f"/api/courses/{course_id}/practice/projects",
                    json={"title": title, "level": "B级", "source_type": "社会问题",
                          "year": 2024, "description": "核心问题描述",
                          "deliverables": "设计方案、作品"},
                    headers=auth(teacher_token))
    pid = r.json()["id"]
    client.post(f"/api/courses/{course_id}/start", headers=auth(token))
    return client.post(f"/api/practice/projects/{pid}/select",
                       headers=auth(token)).json()["id"]


def _to_implement(client, token, rid):
    client.post(f"/api/practice/records/{rid}/design",
                json={"design_text": DESIGN_TEXT}, headers=auth(token))
    r = client.post(f"/api/practice/records/{rid}/design/confirm", headers=auth(token))
    assert r.json()["stage"] == "implement"


def _submit_and_confirm_impl(client, token, rid):
    netlist = _upload(client, token, "b.net", NETLIST_OK.encode())
    client.post(f"/api/practice/records/{rid}/implement",
                json={"circuit_preview_url": "p", "circuit_source_url": "s",
                      "circuit_netlist_url": netlist,
                      "circuit_desc": "主控板电路说明",
                      "code_text": "int main(void){return 0;}"},
                headers=auth(token))
    r = client.post(f"/api/practice/records/{rid}/implement/confirm", headers=auth(token))
    assert r.json()["stage"] == "final"


def test_rollback_implement_to_design(client, teacher_token, pctx):
    token, uid = _fresh_student(client)
    rid = _start_record(client, teacher_token, token, pctx["course_id"], "回退一项目")
    _to_implement(client, token, rid)
    # 先在实现阶段留下提交内容，回退后应保留
    netlist = _upload(client, token, "b.net", NETLIST_OK.encode())
    client.post(f"/api/practice/records/{rid}/implement",
                json={"circuit_preview_url": "p", "circuit_source_url": "s",
                      "circuit_netlist_url": netlist,
                      "circuit_desc": "主控板电路说明",
                      "code_text": "int main(void){return 0;}"},
                headers=auth(token))
    r = client.post(f"/api/practice/records/{rid}/rollback", headers=auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stage"] == "design"
    assert body["design_confirmed_at"] is None          # 确认时间清空，可重新编辑确认
    assert body["circuit_netlist_url"] == netlist       # 后续阶段内容保留不删
    assert body["code_text"] == "int main(void){return 0;}"
    assert _progress(pctx["course_id"], uid) == 25      # 进度回落到方案已提交
    # 留痕可查
    assert any(h["action"] == "rollback_stage" for h in body["history"])


def test_rollback_final_to_implement(client, teacher_token, pctx):
    token, uid = _fresh_student(client)
    rid = _start_record(client, teacher_token, token, pctx["course_id"], "回退二项目")
    _to_implement(client, token, rid)
    _submit_and_confirm_impl(client, token, rid)
    r = client.post(f"/api/practice/records/{rid}/rollback", headers=auth(token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["stage"] == "implement"
    assert body["impl_confirmed_at"] is None
    assert body["design_confirmed_at"] is not None      # 更早阶段的确认不受影响
    assert _progress(pctx["course_id"], uid) == 60      # 已有实现提交 → 60


def test_rollback_rejected_at_design_and_done(client, teacher_token, pctx):
    token, _uid = _fresh_student(client)
    rid = _start_record(client, teacher_token, token, pctx["course_id"], "回退拒绝项目")
    # design 阶段：没有上一步
    r = client.post(f"/api/practice/records/{rid}/rollback", headers=auth(token))
    assert r.status_code == 400
    # 做到 done 后：已交作品不可回退
    _to_implement(client, token, rid)
    _submit_and_confirm_impl(client, token, rid)
    client.post(f"/api/practice/records/{rid}/final",
                json={"files": ["w"], "note": ""}, headers=auth(token))
    r = client.post(f"/api/practice/records/{rid}/rollback", headers=auth(token))
    assert r.status_code == 400
    assert "完成" in r.json()["detail"]


def test_rollback_other_student_404(client, teacher_token, pctx):
    token_a, _ua = _fresh_student(client)
    token_b, _ub = _fresh_student(client)
    rid = _start_record(client, teacher_token, token_a, pctx["course_id"], "回退越权项目")
    _to_implement(client, token_a, rid)
    r = client.post(f"/api/practice/records/{rid}/rollback", headers=auth(token_b))
    assert r.status_code == 404
