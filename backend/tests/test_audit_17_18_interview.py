"""审计#17/#18：面试可恢复续答；LLM 出题须自带关键词，缺失时评估不套规则词。"""
import app.routers.ai as ai_mod
from conftest import auth

LONG = "我负责后端开发，熟悉 Python 和 FastAPI，做过课程项目，遇到问题会先查日志和文档，再拆解步骤逐个解决，最后复盘总结。专业技能方面还在持续学习和练习。"


def _start(client, token):
    r = client.post("/api/ai/interview/start", headers=auth(token),
                    json={"direction": "后端开发"})
    assert r.status_code == 200, r.text
    return r.json()


def test_interview_resume_via_state(client, new_student):
    token, uid, name = new_student
    st = _start(client, token)
    sid = st["session_id"]
    # 答完第 1 题（长答避免触发追问）
    r = client.post("/api/ai/interview/answer", headers=auth(token),
                    json={"session_id": sid, "answer": LONG})
    assert r.status_code == 200 and not r.json()["finished"]
    # 模拟刷新/退出后恢复：state 应给出当前题与进度
    state = client.get(f"/api/ai/interview/{sid}/state", headers=auth(token)).json()
    assert state["status"] == "进行中"
    assert state["current_index"] == 2
    assert state["question"]["index"] == 2
    assert len(state["answered"]) == 1 and state["answered"][0]["score"] is not None
    # 续答能一路打完并出报告
    finished = None
    for _ in range(6):
        cur = client.get(f"/api/ai/interview/{sid}/state", headers=auth(token)).json()
        if cur["status"] == "已完成":
            break
        r = client.post("/api/ai/interview/answer", headers=auth(token),
                        json={"session_id": sid, "answer": LONG})
        finished = r.json()
    rep = client.get(f"/api/ai/interview/{sid}/report", headers=auth(token))
    assert rep.status_code == 200, rep.text


def test_llm_questions_without_keywords_eval_note(client, new_student, monkeypatch):
    token, uid, name = new_student

    def fake_generate(prompt, schema=None):
        if schema and "questions" in schema:
            return {"questions": [{"question": f"模型题{i}"} for i in range(5)]}
        return None  # 评估时 LLM 不可用 → 走规则评估

    monkeypatch.setattr(ai_mod.llm_client, "generate", fake_generate)
    st = _start(client, token)
    assert st["source"] == "llm"
    r = client.post("/api/ai/interview/answer", headers=auth(token),
                    json={"session_id": st["session_id"], "answer": LONG})
    comment = r.json()["evaluation"]["comment"]
    assert "无预置评分关键词" in comment  # 没有套用规则题库关键词
