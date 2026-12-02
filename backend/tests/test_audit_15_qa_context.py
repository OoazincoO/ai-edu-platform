"""审计#15：答疑 prompt 只带最近 10 轮历史（落库仍全量，会话详情可回看全部）。"""
import app.routers.ai as ai_mod
from conftest import auth


def test_prompt_history_truncated_to_last_20_messages(client, new_student, monkeypatch):
    token, uid, name = new_student
    captured = {}

    def fake_generate(prompt, schema=None):
        captured["prompt"] = prompt
        return {"answer": "好的"}

    monkeypatch.setattr(ai_mod.llm_client, "generate", fake_generate)
    sid = None
    for i in range(12):  # 12 轮 = 24 条历史
        r = client.post("/api/ai/qa", headers=auth(token),
                        json={"question": f"第{i}个问题", "session_id": sid})
        assert r.status_code == 200
        sid = r.json()["session_id"]
    # 第 13 问时 prompt 里的历史应只剩最近 20 条：第 0、1 问已被截掉
    r = client.post("/api/ai/qa", headers=auth(token),
                    json={"question": "最后一个问题", "session_id": sid})
    assert "第0个问题" not in captured["prompt"]
    assert "第11个问题" in captured["prompt"]
    # 但会话详情仍能回看全部 26 条
    detail = client.get(f"/api/ai/qa/sessions/{sid}", headers=auth(token)).json()
    assert len(detail["messages"]) == 26
