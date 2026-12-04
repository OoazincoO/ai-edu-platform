"""大模型调用统一封装（OpenAI 兼容协议，与项目1同款实现）。

配置（环境变量，不要把真实 Key 写进代码或提交到仓库）：
- LLM_API_KEY：API Key；未设置时 generate() 直接返回 None，AI 服务层降级规则模拟
- LLM_BASE_URL：兼容协议的服务地址，默认 https://api.openai.com/v1
  （DeepSeek、通义千问、智谱、Kimi 等均提供 OpenAI 兼容地址，换地址与模型即可）
- LLM_MODEL：模型名，默认 gpt-4o-mini
- LLM_TIMEOUT：单次调用超时秒数，默认 60（须小于前端 AI 接口的 120 秒超时，
  避免模型慢响应时前端先掐断、后端实际已调用成功，审计#16）

generate(prompt, schema) 约定：要求模型只返回 JSON 对象，解析成功返回 dict；
无 Key / 网络错误 / 超时 / 非 JSON / 非对象 一律返回 None，由调用方降级。
"""
import json
import os
import re
from typing import Optional

import httpx

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"


def _extract_json(text: str) -> Optional[dict]:
    """从模型输出中提取 JSON 对象：先整体解析，失败再截取首个 {...} 片段。"""
    if not text:
        return None
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except Exception:
        pass
    # 模型有时会夹带解释文字或代码块围栏，整体解析失败时退而截取第一个 {...} 大括号片段再试一次
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None
    return None


def is_configured() -> bool:
    """是否已配置大模型 Key（与 generate() 的降级判定同一口径）。"""
    return bool(os.getenv("LLM_API_KEY"))


def generate(prompt: str, schema: Optional[dict] = None) -> Optional[dict]:
    """调用大模型生成结构化结果（AI 功能的统一入口）。

    参数：prompt 为发给模型的用户提示词；schema 可选，若传入 dict，
    会把其字段名拼进系统提示，要求返回 JSON 包含这些字段。
    返回值：解析成功的 JSON 对象 dict；无 API Key、HTTP 非 200、
    网络错误/超时、返回内容不是 JSON 对象时一律返回 None——这是
    AI 降级的约定：调用方拿到 None 后回退到规则模拟结果，保证接口
    在没有大模型时也能用。本后端为 FastAPI + SQLAlchemy（端口 8001，
    默认 SQLite，三种角色 admin/teacher/student）。
    """
    # 每次调用时现读环境变量而非模块加载时缓存，便于测试/部署时切换配置；无 Key 直接降级，不发请求
    api_key = os.getenv("LLM_API_KEY")
    if not api_key:
        return None
    base_url = os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    model = os.getenv("LLM_MODEL", DEFAULT_MODEL)
    # 超时配置写错（非数字）时不让整个调用崩掉，回退默认 60 秒
    try:
        timeout = float(os.getenv("LLM_TIMEOUT", "60"))
    except ValueError:
        timeout = 60.0
    schema_hint = ""
    if schema:
        keys = "、".join(schema.keys()) if isinstance(schema, dict) else str(schema)
        schema_hint = f"返回的 JSON 必须包含这些字段：{keys}。"
    messages = [
        {"role": "system", "content": "你是一个在线教育平台的 AI 学习助手。只返回一个合法的 JSON 对象，不要输出 Markdown 代码块或任何解释文字。" + schema_hint},
        {"role": "user", "content": prompt},
    ]
    # 任何网络/协议异常都吞掉并降级为 None，不把底层异常抛给业务层，避免 AI 故障拖垮接口
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={"model": model, "messages": messages, "temperature": 0.3},
            )
        # 非 200 视为调用失败，同样走降级，不解析错误体
        if resp.status_code != 200:
            return None
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except Exception:
        return None
    return _extract_json(content)
