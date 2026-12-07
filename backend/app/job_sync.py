"""实时岗位同步：从 Remotive 公开 API 拉取远程岗位，映射后写入 edu_job。

设计口径（与 AI 双通道一致）：
- 数据源 Remotive（https://remotive.com/api/remote-jobs，免 Key 公开接口）。
- 同步岗位 source='remotive'，带 external_id（去重键）与 external_url（原文
  链接）；站内投递只对本地岗位开放，实时岗位由前端引导去原文投递。
- 单分类拉取失败不影响其他分类；全部分类失败则不动数据库、返回失败报告，
  本地岗位照常展示（保底）。
- 只做新增/更新，不删除：某岗位从源头下架后本地保留最后同步的版本，
  synced_at 可看出数据新鲜度。
"""
import html
import re
from datetime import datetime

import httpx
from sqlalchemy.orm import Session

from .models import Job

API_BASE = "https://remotive.com/api/remote-jobs"

# Remotive 分类 → 本平台分类；另按关键词补 AI 方向
CATEGORY_MAP = {
    "software-dev": "后端开发",
    "data": "数据",
    "devops-sysadmin": "云计算",
    "qa": "测试",
}
SEARCH_MAP = {
    "machine learning": "AI算法",
    "frontend": "前端",
}
PER_FEED_LIMIT = 8


def _clean_text(raw: str, limit: int = 3000) -> str:
    """把 Remotive 的 HTML 描述转成纯文本（去标签、反转义、压缩空白）。"""
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", "\n", raw)
    text = html.unescape(text)
    lines = [ln.strip() for ln in text.splitlines()]
    text = "\n".join(ln for ln in lines if ln)
    return text[:limit]


def fetch_feed(params: dict) -> list:
    """拉一个分类/搜索源，失败抛异常由调用方处理。"""
    with httpx.Client(timeout=20) as client:
        resp = client.get(API_BASE, params=params)
        resp.raise_for_status()
        return resp.json().get("jobs", [])


def _map_job(raw: dict, category: str) -> dict:
    """Remotive 岗位 → edu_job 字段。"""
    location = (raw.get("candidate_required_location") or "").strip()
    city = f"远程 · {location}" if location else "远程办公"
    description = _clean_text(raw.get("description") or "")
    return {
        "title": (raw.get("title") or "").strip()[:150],
        "company_name": (raw.get("company_name") or "").strip()[:150],
        "company_intro": None,
        "category": category,
        "city": city,
        "salary": (raw.get("salary") or "").strip()[:50] or "薪资面议",
        "duties": description,
        "requirements": "完整任职要求见原文链接（岗位为海外远程职位，投递在原文页面完成）。",
        "status": 1,
        "source": "remotive",
        "external_id": f"remotive-{raw.get('id')}",
        "external_url": raw.get("url") or "",
    }


def sync_jobs(db: Session, feeds: dict = None) -> dict:
    """执行一次同步，返回统计报告。

    feeds 可注入 {分类名: [原始岗位...]} 以便测试；为 None 时真实拉取。
    """
    report = {"created": 0, "updated": 0, "feeds_ok": 0, "feeds_failed": []}
    feed_defs = [(cat, {"category": slug, "limit": PER_FEED_LIMIT})
                 for slug, cat in CATEGORY_MAP.items()]
    feed_defs += [(cat, {"search": kw, "limit": PER_FEED_LIMIT})
                  for kw, cat in SEARCH_MAP.items()]

    collected = []  # [(category, raw_job)]
    if feeds is not None:
        for cat, raws in feeds.items():
            report["feeds_ok"] += 1
            collected += [(cat, r) for r in raws]
    else:
        for cat, params in feed_defs:
            try:
                raws = fetch_feed(params)
                report["feeds_ok"] += 1
                collected += [(cat, r) for r in raws]
            except Exception:
                report["feeds_failed"].append(cat)

    if report["feeds_ok"] == 0:
        # 全部源失败：不动数据库，本地岗位保底
        return report

    now = datetime.now()
    seen = set()
    for cat, raw in collected:
        if not raw.get("id") or not raw.get("title"):
            continue
        ext_id = f"remotive-{raw['id']}"
        if ext_id in seen:
            continue
        seen.add(ext_id)
        fields = _map_job(raw, cat)
        job = db.query(Job).filter(Job.external_id == ext_id).first()
        if job:
            for k, v in fields.items():
                setattr(job, k, v)
            job.synced_at = now
            report["updated"] += 1
        else:
            db.add(Job(**fields, synced_at=now))
            report["created"] += 1
    db.commit()
    return report
