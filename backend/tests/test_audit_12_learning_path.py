"""审计#12：学习路径 source 必须名实一致——无 Key 标 rule-mock；
LLM 编排合规时真采用并标 llm；LLM 乱编（候选外 id）必须回退规则版。"""
import app.routers.ai as ai_mod
from conftest import auth


def _path(client, token):
    r = client.post("/api/ai/learning-path", headers=auth(token),
                    json={"goal": "AI 工程师", "level": "入门", "weeks": 8})
    assert r.status_code == 200, r.text
    return r.json()


def test_no_key_is_rule_mock(client, student_token):
    res = _path(client, student_token)
    assert res["source"] == "rule-mock"
    assert res["stages"]  # 规则版有内容


def test_llm_stages_actually_used(client, student_token, monkeypatch):
    courses = client.get("/api/courses", params={"size": 100}).json()["items"]
    pick = [courses[0]["id"], courses[1]["id"]]

    def fake_generate(prompt, schema=None):
        return {"stages": [{"name": "模型编排阶段", "description": "由模型生成",
                            "course_ids": pick}]}

    monkeypatch.setattr(ai_mod.llm_client, "generate", fake_generate)
    res = _path(client, student_token)
    assert res["source"] == "llm"
    assert res["stages"][0]["name"] == "模型编排阶段"
    got = [c["course_id"] for c in res["stages"][0]["courses"]]
    assert got == pick  # 返回的正是模型选的课


def test_llm_hallucinated_ids_fall_back_to_rule(client, student_token, monkeypatch):
    def fake_generate(prompt, schema=None):
        return {"stages": [{"name": "乱编", "description": "", "course_ids": [999999]}]}

    monkeypatch.setattr(ai_mod.llm_client, "generate", fake_generate)
    res = _path(client, student_token)
    assert res["source"] == "rule-mock"  # 候选外 id → 不采用、不贴 llm 标签
    assert res["stages"]
