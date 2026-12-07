"""审计#13（改版）：批改落库——批改引擎已并入「作业及考试」模块：
AI 建议与 AI 自动批改的结果照常写入 GradeRecord；手动模式提交后待批改。"""
from conftest import auth

from app.database import SessionLocal
from app.models import GradeRecord

CODE = "def two_sum(nums, target):\n    seen = {}\n    for i, v in enumerate(nums):\n        if target - v in seen:\n            return [seen[target - v], i]\n        seen[v] = i\n"


def _mk_assignment(client, teacher_token, mode):
    r = client.post("/api/teaching/assignments", headers=auth(teacher_token), json={
        "course_id": 1, "title": f"批改模式作业-{mode}", "content": "完成两数之和",
        "total_score": 100, "grading_mode": mode, "status": 1})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _submit(client, token, aid):
    r = client.post(f"/api/teaching/assignments/{aid}/submit", headers=auth(token),
                    json={"content": CODE})
    assert r.status_code == 200, r.text
    return r.json()


def test_ai_suggest_persists_grade_record(client, teacher_token, student_token):
    aid = _mk_assignment(client, teacher_token, "manual")
    sub = _submit(client, student_token, aid)
    db = SessionLocal()
    before = db.query(GradeRecord).count()
    db.close()
    r = client.post(f"/api/teaching/submissions/{sub['id']}/ai-grade",
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    assert 0 <= r.json()["suggested_score"] <= 100
    db = SessionLocal()
    after = db.query(GradeRecord).count()
    db.close()
    assert after == before + 1  # 批改结果已落库


def test_ai_mode_grades_on_submit(client, teacher_token, student_token):
    aid = _mk_assignment(client, teacher_token, "ai")
    sub = _submit(client, student_token, aid)
    assert sub["status"] == "已批改"
    assert sub["score"] is not None and 0 <= sub["score"] <= 100
    assert sub["graded_at"]


def test_manual_mode_waits_for_teacher(client, teacher_token, student_token):
    aid = _mk_assignment(client, teacher_token, "manual")
    sub = _submit(client, student_token, aid)
    assert sub["status"] == "待批改"
    assert sub["score"] is None
