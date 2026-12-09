"""实训项目更换申请测试（决策 5）：选定即锁定、直接改选被拒、申请提交与
重复 pending 拦截、老师批准后项目切换+阶段重置+进度回 10、驳回后一切不变、
学生无权审批、他人记录越权 404。AI 走 conftest 的无 Key 规则降级路径。"""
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


def _fresh_student(client):
    name = "c_" + uuid.uuid4().hex[:10]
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


def _make_project(client, teacher_token, course_id, title):
    r = client.post(f"/api/courses/{course_id}/practice/projects",
                    json={"title": title, "level": "B级", "source_type": "社会问题",
                          "year": 2024, "description": "核心问题描述",
                          "deliverables": "设计方案、作品"},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _enrolled_student_with_project(client, course_id, pid):
    token, uid = _fresh_student(client)
    client.post(f"/api/courses/{course_id}/start", headers=auth(token))
    r = client.post(f"/api/practice/projects/{pid}/select", headers=auth(token))
    assert r.status_code == 200, r.text
    return token, uid, r.json()["id"]


def _progress(course_id, uid):
    db = SessionLocal()
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == uid, LearnRecord.course_id == course_id).first()
    val, status = rec.progress, rec.status
    db.close()
    return val, status


def test_direct_reselect_is_locked(client, teacher_token, pctx):
    cid = pctx["course_id"]
    pa = _make_project(client, teacher_token, cid, "锁定项目A")
    pb = _make_project(client, teacher_token, cid, "锁定项目B")
    token, _uid, rid = _enrolled_student_with_project(client, cid, pa)
    # 直接改选另一个项目 → 400 且提示走更换申请
    r = client.post(f"/api/practice/projects/{pb}/select", headers=auth(token))
    assert r.status_code == 400
    assert "更换申请" in r.json()["detail"]
    # 重复选同一个项目 → 幂等 200，记录不变
    r = client.post(f"/api/practice/projects/{pa}/select", headers=auth(token))
    assert r.status_code == 200 and r.json()["id"] == rid
    assert r.json()["project_id"] == pa


def test_change_request_approve_resets_stage_and_progress(client, teacher_token, pctx):
    cid = pctx["course_id"]
    pa = _make_project(client, teacher_token, cid, "批准流程项目A")
    pb = _make_project(client, teacher_token, cid, "批准流程项目B")
    token, uid, rid = _enrolled_student_with_project(client, cid, pa)
    # 推进到 implement（方案已确认），进度 45
    client.post(f"/api/practice/records/{rid}/design",
                json={"design_text": DESIGN_TEXT}, headers=auth(token))
    client.post(f"/api/practice/records/{rid}/design/confirm", headers=auth(token))
    assert _progress(cid, uid)[0] == 45
    # 提交更换申请 → pending，记录本身毫发无损
    r = client.post(f"/api/practice/records/{rid}/change-requests",
                    json={"to_project_id": pb, "reason": "对项目B更感兴趣"},
                    headers=auth(token))
    assert r.status_code == 200, r.text
    qid = r.json()["id"]
    assert r.json()["status"] == "pending"
    rec = client.get(f"/api/practice/my/{cid}", headers=auth(token)).json()["record"]
    assert rec["project_id"] == pa and rec["stage"] == "implement"
    # 重复提交 pending → 400
    r = client.post(f"/api/practice/records/{rid}/change-requests",
                    json={"to_project_id": pb, "reason": "再提交一次"},
                    headers=auth(token))
    assert r.status_code == 400
    # 老师列表里能看到（按 pending 过滤）
    r = client.get("/api/practice/change-requests",
                   params={"status": "pending"}, headers=auth(teacher_token))
    assert any(x["id"] == qid for x in r.json()["items"])
    # 老师批准 → 项目切换、阶段重置、方案清空、进度回 10
    r = client.post(f"/api/practice/change-requests/{qid}/review",
                    json={"approved": True, "note": "同意"},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"
    rec = client.get(f"/api/practice/my/{cid}", headers=auth(token)).json()["record"]
    assert rec["project_id"] == pb and rec["stage"] == "design"
    assert not rec["design_text"] and rec["design_confirmed_at"] is None
    assert any(h["action"] == "change_project_approved" for h in rec["history"])
    assert _progress(cid, uid) == (10, "学习中")
    # 非 pending 不可重复审批 → 400
    r = client.post(f"/api/practice/change-requests/{qid}/review",
                    json={"approved": True}, headers=auth(teacher_token))
    assert r.status_code == 400


def test_change_request_reject_keeps_everything(client, teacher_token, pctx):
    cid = pctx["course_id"]
    pa = _make_project(client, teacher_token, cid, "驳回流程项目A")
    pb = _make_project(client, teacher_token, cid, "驳回流程项目B")
    token, uid, rid = _enrolled_student_with_project(client, cid, pa)
    client.post(f"/api/practice/records/{rid}/design",
                json={"design_text": DESIGN_TEXT}, headers=auth(token))
    qid = client.post(f"/api/practice/records/{rid}/change-requests",
                      json={"to_project_id": pb, "reason": "想换"},
                      headers=auth(token)).json()["id"]
    r = client.post(f"/api/practice/change-requests/{qid}/review",
                    json={"approved": False, "note": "先把当前项目做完"},
                    headers=auth(teacher_token))
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    assert r.json()["review_note"] == "先把当前项目做完"
    # 项目、阶段、方案、进度全部不变
    rec = client.get(f"/api/practice/my/{cid}", headers=auth(token)).json()["record"]
    assert rec["project_id"] == pa and rec["stage"] == "design"
    assert rec["design_text"] == DESIGN_TEXT
    assert _progress(cid, uid)[0] == 25
    # 驳回后可重新提交新申请（旧申请已非 pending）
    r = client.post(f"/api/practice/records/{rid}/change-requests",
                    json={"to_project_id": pb, "reason": "补充了理由再申请"},
                    headers=auth(token))
    assert r.status_code == 200


def test_change_request_permissions(client, teacher_token, pctx):
    cid = pctx["course_id"]
    pa = _make_project(client, teacher_token, cid, "权限项目A")
    pb = _make_project(client, teacher_token, cid, "权限项目B")
    token_a, _ua, rid_a = _enrolled_student_with_project(client, cid, pa)
    token_b, _ub = _fresh_student(client)
    client.post(f"/api/courses/{cid}/start", headers=auth(token_b))
    # 学生 B 对学生 A 的记录提交申请 → 404
    r = client.post(f"/api/practice/records/{rid_a}/change-requests",
                    json={"to_project_id": pb, "reason": "越权"},
                    headers=auth(token_b))
    assert r.status_code == 404
    # 目标与当前项目相同 → 400
    r = client.post(f"/api/practice/records/{rid_a}/change-requests",
                    json={"to_project_id": pa, "reason": "换自己"},
                    headers=auth(token_a))
    assert r.status_code == 400
    # 正常提交后：学生无权审批（自己的也不行）→ 403
    qid = client.post(f"/api/practice/records/{rid_a}/change-requests",
                      json={"to_project_id": pb, "reason": "正常申请"},
                      headers=auth(token_a)).json()["id"]
    r = client.post(f"/api/practice/change-requests/{qid}/review",
                    json={"approved": True}, headers=auth(token_a))
    assert r.status_code == 403
    # 学生 B 的申请列表看不到学生 A 的申请
    r = client.get("/api/practice/change-requests", headers=auth(token_b))
    assert all(x["id"] != qid for x in r.json()["items"])
    # 不存在的申请审批 → 404
    r = client.post("/api/practice/change-requests/999999/review",
                    json={"approved": True}, headers=auth(teacher_token))
    assert r.status_code == 404
