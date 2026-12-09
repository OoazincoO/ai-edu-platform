"""实训课模块测试：老师建项目、选项目门控、四阶段推进、AI 检测（规则路径）、
网表解析、老师评分、越权 404。AI 走 conftest 的无 Key 规则降级路径。"""
import pytest

from app.database import SessionLocal
from app.models import Course, LearnRecord, Teacher, User
from tests.conftest import auth

DESIGN_TEXT = (
    "本项目主控选用 STM32F103C8T6 单片机。系统模块划分：主控模块、传感采集模块、"
    "显示模块与电源模块。接口与供电：传感器经 I2C 接口接入，串口 UART 输出调试信息，"
    "整机由 5V 电源供电、板载稳压至 3.3V。预期指标：采样精度误差小于 1%，"
    "响应时间小于 100ms，整机功耗小于 2W。"
)
NETLIST_NO_GND = "U1 STM32F103C8T6\nR1 10K\nC1 100nF\nVCC NET1\n"
C_CODE_VENDOR = '#include "stm32f10x.h"\nint main(void) { return 0; }\n'




def _fresh_student(client):
    """注册一个全新学生并返回 (token, user_id)。"""
    import uuid
    from tests.conftest import login
    name = "s_" + uuid.uuid4().hex[:10]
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


def _make_project(client, teacher_token, course_id, title="测试项目"):
    r = client.post(f"/api/courses/{course_id}/practice/projects",
                    json={"title": title, "level": "B级", "source_type": "社会问题",
                          "year": 2024, "description": "核心问题描述",
                          "deliverables": "设计方案、作品"},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _upload(client, token, name, content: bytes):
    r = client.post("/api/uploads/practice", files={"file": (name, content)},
                    headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()["url"]


def test_teacher_creates_project_student_cannot(client, teacher_token, student_token, pctx):
    pid = _make_project(client, teacher_token, pctx["course_id"], "老师建的项目")
    assert pid > 0
    # 学生建项目被拒
    r = client.post(f"/api/courses/{pctx['course_id']}/practice/projects",
                    json={"title": "学生自创项目"}, headers=auth(student_token))
    assert r.status_code == 403
    # 列表可见（老师）
    r = client.get(f"/api/courses/{pctx['course_id']}/practice/projects",
                   headers=auth(teacher_token))
    assert r.status_code == 200 and r.json()["total"] >= 1


def test_select_requires_enrollment(client, teacher_token, pctx):
    pid = _make_project(client, teacher_token, pctx["course_id"], "门控项目")
    token, _uid = _fresh_student(client)
    # 未报名 → 400 提示先加入课程
    r = client.post(f"/api/practice/projects/{pid}/select", headers=auth(token))
    assert r.status_code == 400
    # 报名（免费课直接开始学习）后可选中，进度写回 10
    r = client.post(f"/api/courses/{pctx['course_id']}/start", headers=auth(token))
    assert r.status_code == 200
    r = client.post(f"/api/practice/projects/{pid}/select", headers=auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["stage"] == "design"
    db = SessionLocal()
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == _uid,
        LearnRecord.course_id == pctx["course_id"]).first()
    assert rec.progress == 10
    db.close()


def test_full_flow_gates_and_review(client, teacher_token, pctx):
    pid = _make_project(client, teacher_token, pctx["course_id"], "全流程项目")
    token, uid = _fresh_student(client)
    client.post(f"/api/courses/{pctx['course_id']}/start", headers=auth(token))
    r = client.post(f"/api/practice/projects/{pid}/select", headers=auth(token))
    rid = r.json()["id"]
    # 阶段门控：未确认方案不能提交实现阶段
    r = client.post(f"/api/practice/records/{rid}/implement",
                    json={"circuit_preview_url": "x", "circuit_source_url": "x",
                          "circuit_netlist_url": "x", "code_text": "int main(){}"},
                    headers=auth(token))
    assert r.status_code == 400
    # 提交方案 → AI 检测（规则路径，带 source 标注）
    r = client.post(f"/api/practice/records/{rid}/design",
                    json={"design_text": DESIGN_TEXT}, headers=auth(token))
    assert r.status_code == 200
    r = client.post(f"/api/practice/records/{rid}/design/review", headers=auth(token))
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "rule-mock"
    assert r.json()["feedback"]["checks"]
    # 学生自己确认 → implement
    r = client.post(f"/api/practice/records/{rid}/design/confirm", headers=auth(token))
    assert r.status_code == 200 and r.json()["stage"] == "implement"
    # 三件套上传（网表缺 GND）
    preview = _upload(client, token, "board.png", b"\x89PNG fake")
    source = _upload(client, token, "board.zip", b"PK fake")
    netlist = _upload(client, token, "board.net", NETLIST_NO_GND.encode())
    r = client.post(f"/api/practice/records/{rid}/implement",
                    json={"circuit_preview_url": preview, "circuit_source_url": source,
                          "circuit_netlist_url": netlist,
                          "circuit_desc": "主控板电路，STM32F103 主控",
                          "code_text": C_CODE_VENDOR},
                    headers=auth(token))
    assert r.status_code == 200, r.text
    # 实现检测：网表缺 GND 被检出、厂商头文件跳过编译
    r = client.post(f"/api/practice/records/{rid}/implement/review", headers=auth(token))
    assert r.status_code == 200, r.text
    fb = r.json()["feedback"]
    assert fb["netlist"]["readable"] is True
    assert fb["netlist"]["has_gnd"] is False
    assert any("GND" in s for s in fb["suggestions"])
    assert fb["code_check"]["compile"]["status"] == "skipped"
    assert "stm32" in fb["consistency"]["found"]
    # 确认 → final → 提交作品 → done，进度 100
    r = client.post(f"/api/practice/records/{rid}/implement/confirm", headers=auth(token))
    assert r.json()["stage"] == "final"
    work = _upload(client, token, "work.zip", b"PK work")
    r = client.post(f"/api/practice/records/{rid}/final",
                    json={"files": [work], "note": "完成作品"}, headers=auth(token))
    assert r.status_code == 200 and r.json()["stage"] == "done"
    db = SessionLocal()
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == uid,
        LearnRecord.course_id == pctx["course_id"]).first()
    assert rec.progress == 100 and rec.status == "已完成"
    db.close()


def test_teacher_records_and_score(client, teacher_token, pctx):
    # 用演示学生 student 账号已在其他用例建过记录时直接复用其记录评分路径不可靠，
    # 这里独立走一条精简流程：新学生做到 done 后老师评分
    pid = _make_project(client, teacher_token, pctx["course_id"], "评分项目")
    token, _uid = _fresh_student(client)
    client.post(f"/api/courses/{pctx['course_id']}/start", headers=auth(token))
    rid = client.post(f"/api/practice/projects/{pid}/select",
                      headers=auth(token)).json()["id"]
    client.post(f"/api/practice/records/{rid}/design",
                json={"design_text": DESIGN_TEXT}, headers=auth(token))
    client.post(f"/api/practice/records/{rid}/design/confirm", headers=auth(token))
    netlist = _upload(client, token, "b.net", b"U1 STM32F103\nGND NET\nVCC NET\n")
    client.post(f"/api/practice/records/{rid}/implement",
                json={"circuit_preview_url": "p", "circuit_source_url": "s",
                      "circuit_netlist_url": netlist,
                      "circuit_desc": "主控板电路说明",
                      "code_text": "int main(void){return 0;}"},
                headers=auth(token))
    client.post(f"/api/practice/records/{rid}/implement/confirm", headers=auth(token))
    client.post(f"/api/practice/records/{rid}/final",
                json={"files": ["w"], "note": ""}, headers=auth(token))
    # 老师看本课记录
    r = client.get(f"/api/practice/courses/{pctx['course_id']}/records",
                   headers=auth(teacher_token))
    assert r.status_code == 200
    assert any(x["id"] == rid for x in r.json()["items"])
    # 老师评分
    r = client.post(f"/api/practice/records/{rid}/score",
                    json={"score": 88, "comment": "完成度不错"}, headers=auth(teacher_token))
    assert r.status_code == 200 and r.json()["teacher_score"] == 88
    # 学生能看到评分
    r = client.get(f"/api/practice/my/{pctx['course_id']}", headers=auth(token))
    assert r.json()["record"]["teacher_score"] == 88


def test_other_student_record_404(client, teacher_token, pctx):
    pid = _make_project(client, teacher_token, pctx["course_id"], "越权项目")
    token_a, _ua = _fresh_student(client)
    token_b, _ub = _fresh_student(client)
    client.post(f"/api/courses/{pctx['course_id']}/start", headers=auth(token_a))
    rid = client.post(f"/api/practice/projects/{pid}/select",
                      headers=auth(token_a)).json()["id"]
    # 学生 B 操作学生 A 的记录 → 404
    r = client.post(f"/api/practice/records/{rid}/design",
                    json={"design_text": "篡改"}, headers=auth(token_b))
    assert r.status_code == 404
    r = client.post(f"/api/practice/records/{rid}/design/confirm", headers=auth(token_b))
    assert r.status_code == 404
