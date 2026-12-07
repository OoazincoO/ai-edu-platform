"""AI 学习助手（阶段 C）：智能答疑 / 学习路径推荐 / 作业自动批改 / 学习报告。

统一策略（与项目1同款）：先走 llm_client.generate()，
- 有 LLM_API_KEY 且真实调用返回结构化结果 → source="llm"
- 无 Key / 调用失败 → 规则模拟生成结构化结果 → source="rule-mock"
两种模式返回结构一致，前端页首按 source 如实标注当前模式。
"""
# 本模块接口一览（路由前缀 /api/ai，均需登录）：
#   POST /qa 智能答疑（支持多轮会话）；GET /qa/sessions 会话列表；
#   GET /qa/sessions/{session_id} 会话详情；
#   POST /learning-path 学习路径推荐；POST /grade 作业自动批改；
#   GET|POST /report 学习报告；
#   POST /interview/start 开始数字人面试；POST /interview/answer 提交作答；
#   GET /interview/history 面试历史；GET /interview/{session_id}/report 面试报告。
import ast
import hashlib
import json
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket
from sqlalchemy.orm import Session

from .. import code_runner, llm_client
from ..terminal import run_terminal
from ..database import get_db
from ..models import (AIChatLog, CodeSnippet, Course, CourseTopology,
                      GradeRecord, InterviewRecord, Job, LearnRecord, Teacher,
                      User)
from ..schemas import (CodeEditIn, GradeIn, GradeRecordOut, InterviewAnswerIn,
                       InterviewStartIn, LearningPathIn, QAIn, RunCodeIn,
                       SnippetIn)
from ..security import get_current_user, get_optional_user, require_roles

router = APIRouter(prefix="/api/ai", tags=["AI学习助手"])


def _llm(prompt: str, schema: Optional[dict] = None) -> Optional[dict]:
    """真实大模型入口；无 Key 时 llm_client 返回 None，自动降级规则模拟。"""
    try:
        result = llm_client.generate(prompt, schema)
    except Exception:
        return None
    return result if isinstance(result, dict) else None


@router.post("/run-code")
def run_student_code(body: RunCodeIn, user: User = Depends(get_current_user)):
    """作业批改内嵌运行环境：学生代码先过静态安全检查，通过后才在
    沙箱子进程中运行并回传输出（检查逻辑与资源上限见 app/code_runner.py）。

    返回：{status: blocked|ok|error|timeout|compile_error|unavailable,
           issues, stdout, stderr, duration_ms}
    """
    if not body.code.strip():
        raise HTTPException(status_code=400, detail="代码为空")
    return code_runner.run_code(body.code, body.language)


@router.post("/code-edit")
def code_edit(body: CodeEditIn, user: User = Depends(get_current_user)):
    """AI 改码（AI 编程工坊）：按学生的自然语言指令修改代码。

    返回 {code 修改后完整代码, explanation 改动说明, source}；前端先预览、
    学生点「应用」才写进编辑器。无 Key/调用失败时如实降级：原样返回代码
    并说明规则模式不具备改码能力，绝不假装改过。改后的代码要运行仍走
    /ai/run-code 的安全检查与沙箱，不新增风险面。
    """
    if not body.code.strip():
        raise HTTPException(status_code=400, detail="代码为空")
    prompt = (
        f"你是一名编程导师，正在帮学生修改一段 {body.language} 代码。\n"
        f"学生的修改要求：{body.instruction}\n"
        f"原代码：\n{body.code}\n"
        "请按要求修改代码，只做必要的改动，保持编程语言与整体结构不变，"
        "不要添加与要求无关的功能。\n"
        '严格返回 JSON：{"code": "修改后的完整代码", '
        '"explanation": "用中文简要说明改了什么"}'
    )
    result = _llm(prompt, {"code": "str", "explanation": "str"})
    if result and isinstance(result.get("code"), str) and result["code"].strip():
        return {"code": result["code"],
                "explanation": str(result.get("explanation") or "已按要求修改代码。"),
                "source": "llm"}
    return {"code": body.code,
            "explanation": "当前为规则模拟模式（未配置大模型 Key），不具备改码能力，"
                           "代码未做任何修改；配置 LLM_API_KEY 后即可使用 AI 改码。",
            "source": "rule-mock"}


def _snippet_out(snippet: CodeSnippet) -> dict:
    """代码片段的统一出参形状。"""
    return {"id": snippet.id, "title": snippet.title,
            "language": snippet.language, "code": snippet.code,
            "updated_at": snippet.updated_at.isoformat() if snippet.updated_at else None}


@router.post("/snippets")
def create_snippet(body: SnippetIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """保存一段代码到当前账号名下（AI 编程工坊的保存功能）。"""
    snippet = CodeSnippet(user_id=user.id, title=body.title.strip(),
                          language=body.language, code=body.code)
    db.add(snippet)
    db.commit()
    db.refresh(snippet)
    return _snippet_out(snippet)


@router.get("/snippets")
def list_snippets(user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """列出当前账号保存的全部代码片段（按最近修改倒序，含代码正文，前端直接载入）。"""
    rows = (db.query(CodeSnippet).filter(CodeSnippet.user_id == user.id)
            .order_by(CodeSnippet.updated_at.desc(), CodeSnippet.id.desc()).all())
    return [_snippet_out(s) for s in rows]


@router.put("/snippets/{snippet_id}")
def update_snippet(snippet_id: int, body: SnippetIn,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """覆盖保存已有片段；不是自己的片段统一 404，不泄露存在性。"""
    snippet = (db.query(CodeSnippet)
               .filter(CodeSnippet.id == snippet_id,
                       CodeSnippet.user_id == user.id).first())
    if not snippet:
        raise HTTPException(status_code=404, detail="代码片段不存在")
    snippet.title = body.title.strip()
    snippet.language = body.language
    snippet.code = body.code
    db.commit()
    db.refresh(snippet)
    return _snippet_out(snippet)


@router.delete("/snippets/{snippet_id}")
def delete_snippet(snippet_id: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """删除自己的代码片段；不是自己的统一 404。"""
    snippet = (db.query(CodeSnippet)
               .filter(CodeSnippet.id == snippet_id,
                       CodeSnippet.user_id == user.id).first())
    if not snippet:
        raise HTTPException(status_code=404, detail="代码片段不存在")
    db.delete(snippet)
    db.commit()
    return {"deleted": True}


@router.websocket("/terminal")
async def terminal_ws(websocket: WebSocket, token: str = "",
                      db: Session = Depends(get_db)):
    """AI 编程工坊的交互终端（WebSocket + PTY，会话逻辑在 app/terminal.py）。

    浏览器 WebSocket 无法设置 Authorization 头，令牌走查询参数，
    校验口径与普通接口一致（签名/账号状态/令牌版本，复用 get_optional_user）。
    协议：连上后先发 {language, code}；安全检查不过回 blocked 并关连接；
    之后入 {type: input|resize}、出 {type: output|exit|...}。
    """
    user = get_optional_user(token or None, db)
    if not user:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    try:
        start = await websocket.receive_json()
    except Exception:
        await websocket.close()
        return
    code = str(start.get("code") or "")
    language = str(start.get("language") or "Python")
    issues = code_runner.check_code(code, language)
    if issues:
        await websocket.send_json({"type": "blocked", "issues": issues})
        await websocket.close()
        return
    await run_terminal(websocket, user.id, language, code)
    try:
        await websocket.close()
    except Exception:
        pass


@router.get("/mode")
def ai_mode(user: User = Depends(get_current_user)):
    """当前 AI 模式：配置了 LLM_API_KEY 返回 llm，否则 rule-mock。

    供前端进页面时实时查询展示，避免横幅停留在默认提示与实际模式不符。
    """
    return {"mode": "llm" if llm_client.is_configured() else "rule-mock"}


def _course_locked_for(course, user, db) -> bool:
    """付费未购锁定判定（详情/拓扑/答疑共用同一口径）：免费课不锁；
    管理员与本课讲师不锁；其余用户以有无学习记录（付费成功才生成）为准。"""
    if course.is_free or user.role == "admin":
        return False
    if course.teacher and course.teacher.user_id == user.id:
        return False
    return db.query(LearnRecord).filter(
        LearnRecord.user_id == user.id,
        LearnRecord.course_id == course.id).first() is None


# ================= 0. 课程知识拓扑（按课程内容生成） =================
# 拓扑图不是写死的章节直线：节点与前置边由课程的真实内容生成——
# 章节标题 + 每章讲义（老师上传/挂载的文档）里的「学习要点」。
# 优先大模型提炼知识点与依赖关系；无 Key/失败时规则生成（取讲义要点、
# 章内顺序相连、章间桥接、关键词重叠补跨章边）。结果按内容哈希缓存，
# 老师修改章节或讲义后哈希变化、自动重新生成。

def _chapter_doc_points(chapter) -> list:
    """读取章节讲义中本章「学习要点」条目（仅本站托管的 /docs/*.html）。

    讲义文件在仓库 frontend/public 下（与后端同仓库部署）；外部文档、
    文件缺失或小节对不上时返回空列表，生成时自动退回只用章节标题。
    """
    url = (chapter.doc_url or "").split("#")[0].split("?")[0]
    if not url.startswith("/docs/") or not url.endswith(".html"):
        return []
    path = Path(__file__).resolve().parents[3] / "frontend" / "public" / url.lstrip("/")
    try:
        html = path.read_text(encoding="utf-8")
    except OSError:
        return []
    sec = re.search(rf'<section id="ch{chapter.sort}">(.*?)</section>', html, re.S)
    # 整课一份讲义时按小节取要点；一章一份讲义（现行规则）时整页都是本章，直接全取
    scope = sec.group(1) if sec else html
    items = re.findall(r"<li>(.*?)</li>", scope, re.S)
    return [re.sub(r"<[^>]+>", "", it).strip() for it in items if it.strip()]


_POINT_VERBS = ("系统掌握", "了解", "建立", "熟悉", "明确", "掌握", "理解",
                "跟随", "梳理", "完成", "学会", "认识", "使用", "通过")


def _shorten_point(text: str) -> str:
    """把讲义要点长句压缩成拓扑节点标签：去掉句首动词、截到首个分句，
    仍过长时优先在「的/与/和」处断开，最长 18 字。"""
    t = (text or "").strip()
    for v in _POINT_VERBS:
        if t.startswith(v):
            t = t[len(v):]
            break
    t = re.split(r"[，：:；。]", t)[0].strip()
    if len(t) > 18:
        cut = max(t.rfind("的", 6, 18), t.rfind("与", 6, 18), t.rfind("和", 6, 18))
        t = t[:cut] if cut > 6 else t[:18]
    return t.rstrip(" →·、」』）)") or (text or "")[:12]


def _rule_topology(chapters, points_by_chapter) -> dict:
    """规则生成拓扑：每章取讲义要点为知识点（无讲义时拆章节标题），
    章内按顺序相连、相邻章桥接，再按 3 字片段重叠补跨章前置边。"""
    nodes, edges = [], []
    per_chapter_ids = []
    for ch in chapters:
        labels = [_shorten_point(p) for p in (points_by_chapter.get(ch.id) or [])[:4]]
        labels = [lb for lb in dict.fromkeys(labels) if lb]
        if not labels:
            base = re.sub(r"^第[一二三四五六七八九十\d]+章\s*", "", ch.title or "")
            labels = [p for p in re.split(r"[与和及、]", base) if p][:3] or [base[:12]]
        ids = []
        for lb in labels:
            nid = f"n{len(nodes) + 1}"
            nodes.append({"id": nid, "label": lb, "chapter_id": ch.id,
                          "chapter_sort": ch.sort})
            ids.append(nid)
        edges += [{"from": a, "to": b} for a, b in zip(ids, ids[1:])]
        per_chapter_ids.append(ids)
    for prev, cur in zip(per_chapter_ids, per_chapter_ids[1:]):
        if prev and cur:
            edges.append({"from": prev[-1], "to": cur[0]})
    # 跨章关键词重叠：后章知识点与前章知识点共享 3 字片段 → 补一条前置边（上限 6 条）
    def grams(s):
        return {s[i:i + 3] for i in range(max(0, len(s) - 2))}
    node_by_id = {n["id"]: n for n in nodes}
    have = {(e["from"], e["to"]) for e in edges}
    cross = 0
    for later in nodes:
        for earlier in nodes:
            if earlier["chapter_sort"] >= later["chapter_sort"]:
                continue
            if (earlier["id"], later["id"]) in have or cross >= 6:
                continue
            if grams(earlier["label"]) & grams(later["label"]):
                edges.append({"from": earlier["id"], "to": later["id"]})
                have.add((earlier["id"], later["id"]))
                cross += 1
    return {"nodes": nodes, "edges": edges}


def _llm_topology(course, chapters, points_by_chapter) -> Optional[dict]:
    """大模型生成拓扑：把课程真实内容喂给模型提炼知识点与前置边，
    返回前严格校验（节点标注章节、边两端存在、无自环、数量封顶）。"""
    lines = [f"课程《{course.title}》：{course.intro or ''}"]
    for ch in chapters:
        pts = points_by_chapter.get(ch.id) or []
        lines.append(f"chapter_sort={ch.sort}《{ch.title}》学习要点："
                     + ("；".join(pts) if pts else "（无讲义要点，按章节标题理解）"))
    prompt = ("你是课程知识结构分析师。根据下面这门课的真实内容（章节与讲义要点），"
              "提炼一张知识拓扑图：每章提炼 2-4 个知识点（label 不超过 10 个字），"
              "每个知识点标注所属章节的 chapter_sort；edges 表示前置关系"
              "（先学 from 才能学 to），要包含章内顺序与跨章依赖。\n" + "\n".join(lines))
    data = _llm(prompt, {"nodes": "知识点数组，元素含 id、label、chapter_sort",
                         "edges": "前置边数组，元素含 from、to（均为节点 id）"})
    if not data or not isinstance(data.get("nodes"), list):
        return None
    sort_to_id = {ch.sort: ch.id for ch in chapters}
    nodes, seen = [], set()
    for raw in data["nodes"][:24]:
        if not isinstance(raw, dict) or not raw.get("label"):
            continue
        try:
            sort = int(raw.get("chapter_sort"))
        except (TypeError, ValueError):
            continue
        if sort not in sort_to_id:
            continue
        nid = str(raw.get("id") or f"n{len(nodes) + 1}")
        if nid in seen:
            nid = f"n{len(nodes) + 1}"
        seen.add(nid)
        nodes.append({"id": nid, "label": str(raw["label"])[:16],
                      "chapter_id": sort_to_id[sort], "chapter_sort": sort})
    if len(nodes) < len(chapters):
        return None
    ids = {n["id"] for n in nodes}
    edges, seen_e = [], set()
    for raw in (data.get("edges") or [])[:40]:
        if not isinstance(raw, dict):
            continue
        a, b = str(raw.get("from")), str(raw.get("to"))
        if a in ids and b in ids and a != b and (a, b) not in seen_e:
            edges.append({"from": a, "to": b})
            seen_e.add((a, b))
    return {"nodes": nodes, "edges": edges}


# 接口：GET /api/ai/topology/{course_id} —— 需登录
@router.get("/topology/{course_id}")
def course_topology(course_id: int, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """按课程内容生成知识拓扑图（节点=知识点、边=前置关系）。

    内容指纹（课程标题/简介 + 各章标题 + 讲义要点）未变时直接返回缓存；
    变化时重新生成并回写缓存，老师改内容后学生看到的拓扑随之更新。
    """
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "课程不存在")
    chapters = sorted(course.chapters, key=lambda c: c.sort)
    if not chapters:
        return {"nodes": [], "edges": [], "source": "rule-mock", "cached": False}
    # 付费未购锁定（与课程详情同一口径）：讲义要点属于付费内容，未购时
    # 拓扑只按公开的章节标题生成，不读取讲义；管理员与本课讲师不受限。
    locked = _course_locked_for(course, user, db)
    points_by_chapter = {ch.id: ([] if locked else _chapter_doc_points(ch))
                         for ch in chapters}
    fingerprint = (course.title or "") + "|" + (course.intro or "") + "|" + "|".join(
        f"{ch.sort}:{ch.title}:" + "/".join(points_by_chapter[ch.id]) for ch in chapters)
    content_hash = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()
    cache = db.query(CourseTopology).filter_by(course_id=course_id).first()
    if cache and cache.content_hash == content_hash and cache.graph_json:
        return {**json.loads(cache.graph_json), "source": cache.source, "cached": True}
    graph = _llm_topology(course, chapters, points_by_chapter)
    source = "llm"
    if graph is None:
        graph = _rule_topology(chapters, points_by_chapter)
        source = "rule-mock"
    if cache:
        cache.content_hash, cache.graph_json, cache.source = content_hash, json.dumps(graph, ensure_ascii=False), source
    else:
        db.add(CourseTopology(course_id=course_id, content_hash=content_hash,
                              graph_json=json.dumps(graph, ensure_ascii=False), source=source))
    db.commit()
    return {**graph, "source": source, "cached": False}


# ================= 1. 智能答疑 =================

def _course_context(course: Optional[Course]) -> str:
    """辅助函数：把课程拼成一段文本上下文（标题/分类/体系/方向/等级/简介/目录）。

    供答疑的真实大模型 prompt 与规则模拟答案共同引用；未关联课程时返回空串。
    """
    if not course:
        return ""
    chapters = "、".join(ch.title for ch in course.chapters) or "暂无目录"
    return (f"课程《{course.title}》（{course.category}/{course.tech_system or ''}/"
            f"{course.direction or ''}/{course.level}）：{course.intro or ''}；目录：{chapters}")


def _mock_qa_answer(question: str, course: Optional[Course],
                    history: list[AIChatLog]) -> str:
    """辅助函数：规则模拟版答疑（大模型不可用时的降级实现）。

    生成方式：课程上下文开头 + 多轮追问衔接句 + 关键词命中要点
    （未命中给通用三步法）+ 拓展建议 + 规则模拟声明。
    """
    ctx = _course_context(course)
    # 多轮：识别追问并引用上一轮主题
    prev_q = next((h.content for h in reversed(history) if h.role == "user"), None)
    follow_up = bool(prev_q) and any(
        k in question for k in ("那", "它", "呢", "举例", "比如", "为什么", "怎么用", "区别"))
    parts = []
    if course:
        parts.append(f"结合你正在看的课程来看：{ctx}。")
    if follow_up:
        parts.append(f"接着你上一个问题「{prev_q}」继续说：")
    # 按关键词给要点式解答（规则模拟）
    kw_rules = [
        (("梯度下降", "梯度"), "梯度下降的核心是沿着损失函数下降最快的反方向更新参数：先算梯度，再按 学习率×梯度 更新。学习率太大会震荡甚至发散，太小则收敛很慢。"),
        (("过拟合",), "过拟合是模型把训练数据的噪声也记住了，表现为训练误差低、测试误差高。常用对策：增加数据、正则化（L1/L2）、交叉验证、早停和简化模型。"),
        (("正则",), "正则化是在损失函数后加一个惩罚项（如 L2 的 λ·Σw²），限制参数过大，从而降低模型复杂度、缓解过拟合。"),
        (("递归",), "递归是函数调用自身：必须有终止条件（基线情形）和向基线情形收敛的递归调用两部分，缺了终止条件会无限递归爆栈。"),
        (("装饰器",), "装饰器本质是接收函数、返回新函数的高阶函数，用 @语法糖 在不改原函数代码的前提下增加日志、计时、权限等横切逻辑。"),
        (("索引", "index"), "数据库索引是 B+ 树结构，能把全表扫描变成树查找；代价是占空间且拖慢写入，所以只给高频查询字段建索引。"),
        (("进程", "线程"), "进程是资源分配的基本单位，线程是 CPU 调度的基本单位；同一进程的线程共享内存空间，进程之间默认相互隔离。"),
    ]
    hit = next((text for keys, text in kw_rules if any(k in question for k in keys)), None)
    if hit:
        parts.append(hit)
    else:
        parts.append(
            f"关于「{question}」，可以先抓住三点：①先明确它的定义和要解决的问题；"
            "②再看一个最小可运行的例子，把输入输出对上；③最后想它和相近概念的区别与适用场景。")
    parts.append("知识点拓展：建议把这个问题和课程目录里相邻章节连起来复习，并动手写一小段代码/做一道练习验证理解（光看懂不等于会用）。")
    parts.append("（以上为规则模拟回答：未配置大模型 Key 时按课程上下文与关键词规则生成；配置 LLM_API_KEY 后将切换为真实大模型解答。）")
    return "\n".join(parts)


# 接口：POST /api/ai/qa —— 需登录
@router.post("/qa")
def qa(body: QAIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """智能答疑（支持多轮会话）。

    权限：需登录；历史对话只取当前用户在该会话内的记录。
    参数：body 为 QAIn（question 问题、course_id 可选关联课程、
    session_id 可选会话 id，不传则新建会话）。
    降级逻辑：先把课程上下文+历史对话+问题拼成 prompt 调真实大模型，
    返回带 answer 字段才用它（source="llm"）；无 Key/调用失败/结果
    不合规时回退 _mock_qa_answer 规则模拟（source="rule-mock"）。
    问答双方消息都会落库（AIChatLog），供会话列表/详情回看。
    返回：{"session_id", "course_id", "answer", "source"}；
    问题为空 400，关联课程不存在 404。
    """
    if not body.question.strip():
        raise HTTPException(status_code=400, detail="问题不能为空")
    course = None
    if body.course_id:
        course = db.get(Course, body.course_id)
        if not course:
            raise HTTPException(status_code=404, detail="课程不存在")
    # 会话 id：前端续聊时回传原 id；新会话由后端生成，保证多轮上下文能串起来
    session_id = body.session_id or uuid.uuid4().hex
    # 付费未购锁定：关联了付费课程且用户未购买时，小艾不回答本课内容问题，
    # 直接返回购买提示（source="locked"），不调用大模型也不走规则答疑，
    # 防止课程内容经问答泄露；问答双方照常落库，会话历史保持完整
    if course and _course_locked_for(course, user, db):
        answer = (f"《{course.title}》是付费课程，你还没有购买它，"
                  "小艾暂时不能陪你学这门课的内容。付费成功后，本课的视频、"
                  "文档和答疑会一起解锁；在那之前，可以先看看课程目录和简介，"
                  "或者去免费课程那边问小艾。")
        db.add(AIChatLog(user_id=user.id, course_id=body.course_id,
                         session_id=session_id, role="user", content=body.question))
        db.add(AIChatLog(user_id=user.id, course_id=body.course_id,
                         session_id=session_id, role="assistant", content=answer))
        db.commit()
        return {"session_id": session_id, "course_id": body.course_id,
                "answer": answer, "source": "locked"}
    history = (db.query(AIChatLog)
               .filter(AIChatLog.user_id == user.id, AIChatLog.session_id == session_id)
               .order_by(AIChatLog.id).all())
    # 上下文窗口控制（审计#15）：拼 prompt 只带最近 10 轮（20 条），
    # 避免长会话 token 成本线性膨胀、迟早超上下文；落库仍是全量，不影响回看
    history = history[-20:]
    prompt = (f"课程上下文：{_course_context(course)}\n"
              f"历史对话：{[ (h.role, h.content) for h in history ]}\n学生提问：{body.question}")
    # AI 降级判断点：llm 结果存在且 answer 非空才算真实模型成功
    llm = _llm(prompt, {"answer": "str"})
    if llm and llm.get("answer"):
        answer, source = str(llm["answer"]), "llm"
    else:
        answer, source = _mock_qa_answer(body.question, course, history), "rule-mock"
    # 一问一答两条记录同事务落库，会话历史因此完整
    db.add(AIChatLog(user_id=user.id, course_id=body.course_id,
                     session_id=session_id, role="user", content=body.question))
    db.add(AIChatLog(user_id=user.id, course_id=body.course_id,
                     session_id=session_id, role="assistant", content=answer))
    db.commit()
    return {"session_id": session_id, "course_id": body.course_id,
            "answer": answer, "source": source}


@router.get("/qa/sessions")
def qa_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """历史会话列表：按 session 聚合，取首个问题作标题。

    接口：GET /api/ai/qa/sessions
    权限：需登录；数据范围严格限定当前用户。
    返回：会话摘要列表（session_id、course_id、标题、消息数、
    创建/更新时间），按最近更新倒序。
    """
    logs = (db.query(AIChatLog).filter(AIChatLog.user_id == user.id)
            .order_by(AIChatLog.id).all())
    sessions: dict[str, dict] = {}
    for log in logs:
        s = sessions.setdefault(log.session_id, {
            "session_id": log.session_id, "course_id": log.course_id,
            "title": None, "message_count": 0,
            "created_at": log.created_at, "updated_at": log.created_at})
        if log.role == "user" and not s["title"]:
            s["title"] = log.content[:40]
        s["message_count"] += 1
        s["updated_at"] = log.created_at
    return sorted(sessions.values(), key=lambda x: x["updated_at"], reverse=True)


# 接口：GET /api/ai/qa/sessions/{session_id} —— 需登录
@router.get("/qa/sessions/{session_id}")
def qa_session_detail(session_id: str, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    """会话详情：返回某会话的全部消息（按发送顺序）。

    权限：需登录；查询同时限定 user_id 与 session_id，
    他人的会话查不到、按 404「会话不存在」处理。
    返回：{"session_id", "course_id", "messages": [{role, content, created_at}]}。
    """
    logs = (db.query(AIChatLog)
            .filter(AIChatLog.user_id == user.id, AIChatLog.session_id == session_id)
            .order_by(AIChatLog.id).all())
    if not logs:
        raise HTTPException(status_code=404, detail="会话不存在")
    return {"session_id": session_id, "course_id": logs[0].course_id,
            "messages": [{"role": l.role, "content": l.content,
                          "created_at": l.created_at} for l in logs]}


# ================= 2. 学习路径推荐 =================

# 等级排序映射：用于比较学生自报水平与阶段等级，决定从哪个阶段起推
_LEVEL_ORDER = {"入门": 0, "进阶": 1, "高级": 2}


def _course_hours(c: Course) -> float:
    """辅助函数：估算一门课的总学时（各章节分钟数求和后换算成小时）。"""
    minutes = sum(ch.duration_minutes or 0 for ch in c.chapters)
    return round(minutes / 60, 1) if minutes else 6.0  # 无章节时长时按 6 小时/门估算


def _path_course_view(c: Course, goal: str, records: dict) -> dict:
    """辅助函数：把一门课拼成路径阶段里的课程视图（规则版与 LLM 版共用）。

    reason 在此统一生成：方向匹配说明 + 评分 + 类别，在学课程追加进度提示；
    estimated_hours 按章节时长估算。两种来源只差「谁选的课」，视图口径一致。
    """
    reason = (f"与目标「{goal}」方向匹配（{c.tech_system or ''}/{c.direction or ''}），"
              f"评分 {c.rating}，{c.category}课程")
    rec = records.get(c.id)
    if rec:
        reason += f"；你已在学，当前进度 {rec.progress:.0f}%，建议优先学完"
    return {"course_id": c.id, "title": c.title, "category": c.category,
            "level": c.level, "reason": reason,
            "estimated_hours": _course_hours(c),
            "progress": rec.progress if rec else 0}


def _rule_path_stages(body: LearningPathIn, goal: str, courses: list,
                      records: dict, done_ids: set) -> list:
    """规则版路径：按等级分三阶段，每阶段按目标匹配度+评分排序取课。

    匹配度打分：目标分词命中课程文本 +3/个，热门方向关键词同现 +2/个；
    第三阶段优先认证/实训类。已学完的课剔除，低于学生自报水平的阶段跳过。
    """
    def match_score(c: Course) -> int:
        text = f"{c.title} {c.tech_system or ''} {c.direction or ''} {c.intro or ''}"
        score = 0
        for token in re.split(r"[\s,，、/]+", goal):
            if token and token in text:
                score += 3
        for key in ("AI", "机器学习", "深度学习", "大数据", "云计算", "后端", "Python",
                    "数据", "算法", "云原生", "Spark", "Hadoop"):
            if key in goal and key in text:
                score += 2
        return score

    stage_defs = [
        ("第一阶段 · 基础入门", "打牢基础概念与工具使用", "入门"),
        ("第二阶段 · 核心进阶", "系统掌握核心技能并做实训", "进阶"),
        ("第三阶段 · 实战与认证", "项目实战与认证冲刺，面向求职", "高级"),
    ]
    start_level = _LEVEL_ORDER.get(body.level, 0)
    stages, used = [], set()
    for idx, (name, desc, lvl) in enumerate(stage_defs):
        if _LEVEL_ORDER[lvl] < start_level:
            continue  # 已高于该阶段水平则跳过
        pool = [c for c in courses if c.level == lvl and c.id not in done_ids
                and c.id not in used]
        if idx == 2:  # 第三阶段优先认证/实训类
            pool.sort(key=lambda c: (c.category not in ("认证", "实训"),
                                     -match_score(c), -c.rating))
        else:
            pool.sort(key=lambda c: (-match_score(c), -c.rating))
        picked = [_path_course_view(c, goal, records) for c in pool[:2]]
        used.update(p["course_id"] for p in picked)
        if picked:
            stages.append({"name": name, "description": desc, "courses": picked})
    return stages


def _llm_path_stages(body: LearningPathIn, goal: str, courses: list,
                     records: dict, done_ids: set) -> Optional[list]:
    """LLM 版路径：把候选课程清单交给大模型编排，校验通过才采用（审计#12）。

    候选 = 上架且未学完的课程（id/标题/等级/类别）。要求模型返回
    {"stages": [{"name", "description", "course_ids": [...]}]}；
    校验：1–3 个阶段、每阶段 1–3 门、course_ids 必须全部在候选内、
    不重复、至少选出 1 门。任一不合规返回 None，调用方回退规则版——
    source 只在真正采用模型编排时才标 llm，杜绝「贴标签造假」。
    """
    candidates = [c for c in courses if c.id not in done_ids]
    if not candidates:
        return None
    cand_text = "\n".join(
        f"- id={c.id} 《{c.title}》 等级={c.level} 类别={c.category} "
        f"方向={c.direction or ''}" for c in candidates)
    llm = _llm(
        f"为当前水平「{body.level}」、目标「{goal}」的学生编排学习路径。\n"
        f"只能从下列候选课程中选课，按由浅入深分 2–3 个阶段，每阶段 1–3 门：\n{cand_text}\n"
        '返回 JSON：{"stages": [{"name": "阶段名", "description": "阶段说明", '
        '"course_ids": [课程id, ...]}]}',
        {"stages": "list"})
    if not llm or not isinstance(llm.get("stages"), list):
        return None
    by_id = {c.id: c for c in candidates}
    stages, used = [], set()
    for raw in llm["stages"][:3]:
        if not isinstance(raw, dict):
            return None
        ids = raw.get("course_ids")
        if not isinstance(ids, list) or not ids or len(ids) > 3:
            return None
        picked = []
        for cid in ids:
            if cid not in by_id or cid in used:
                return None  # 出现候选外/重复课程 → 整体不可信，回退规则版
            used.add(cid)
            picked.append(_path_course_view(by_id[cid], goal, records))
        stages.append({"name": str(raw.get("name") or f"第{len(stages) + 1}阶段"),
                       "description": str(raw.get("description") or ""),
                       "courses": picked})
    return stages or None


# 接口：POST /api/ai/learning-path —— 需登录
@router.post("/learning-path")
def learning_path(body: LearningPathIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """学习路径推荐：按目标与当前水平生成分阶段选课方案。

    权限：需登录；会读取当前用户的学习记录来剔除已学完课程、
    标注在学课程进度（数据范围限定当前用户）。
    参数：body 为 LearningPathIn（goal 目标、level 自报水平、weeks 计划周数）。
    来源口径（审计#12 已修正，此前是「规则内容贴 llm 标签」的造假实现）：
    先请大模型在候选课程内编排阶段并做严格校验，通过才真正采用模型结果
    并标 source="llm"；无 Key/调用失败/编排不合规一律回退规则版并如实
    标 source="rule-mock"。两种来源返回结构一致。
    返回：{"goal", "level", "source", "already_completed",
    "stages", "total_estimated_hours", "weeks_hint", "tips"}；
    目标为空返回 400。
    """
    goal = body.goal.strip()
    if not goal:
        raise HTTPException(status_code=400, detail="目标不能为空")
    records = {r.course_id: r for r in db.query(LearnRecord)
               .filter(LearnRecord.user_id == user.id).all()}
    courses = db.query(Course).filter(Course.status == 1).all()
    done_ids = {cid for cid, r in records.items() if r.progress >= 100}

    stages = _llm_path_stages(body, goal, courses, records, done_ids)
    source = "llm" if stages else "rule-mock"
    if not stages:
        stages = _rule_path_stages(body, goal, courses, records, done_ids)

    total_hours = round(sum(p["estimated_hours"] for s in stages for p in s["courses"]), 1)
    return {
        "goal": goal, "level": body.level, "source": source,
        "already_completed": [records[cid].course.title for cid in done_ids
                              if records[cid].course],
        "stages": stages, "total_estimated_hours": total_hours,
        "weeks_hint": body.weeks,
        "tips": f"共 {len(stages)} 个阶段、约 {total_hours} 小时；按 {body.weeks} 周规划，"
                f"平均每周约 {round(total_hours / max(body.weeks, 1), 1)} 小时。"
                "先学完已在学的课程再进入下一阶段，每阶段结束做一次作业批改/自测查漏。",
    }


# ================= 3. 作业自动批改 =================

def _save_grade(db: Session, user: User, body: GradeIn, result: dict) -> GradeRecord:
    """把一次批改结果落库（审计#13）：题目/代码/总分/来源 + 完整结果 JSON。"""
    rec = GradeRecord(
        user_id=user.id, course_id=body.course_id, problem=body.problem,
        code=body.code, language=body.language,
        total=int(result.get("total") or 0),
        source=str(result.get("source") or "rule-mock"),
        result_json=json.dumps(result, ensure_ascii=False, default=str))
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def _grade_record_out(rec: GradeRecord) -> GradeRecordOut:
    """批改记录输出：回填学生昵称、课程名，并把 result_json 解析回 dict。"""
    out = GradeRecordOut.model_validate(rec)
    out.nickname = (rec.user.nickname or rec.user.username) if rec.user else None
    out.course_title = rec.course.title if rec.course else None
    try:
        out.result = json.loads(rec.result_json or "{}")
    except json.JSONDecodeError:
        out.result = None
    return out


# 接口：POST /api/ai/grade —— 需登录（批改结果落库，见 GradeRecord）
@router.post("/grade")
def grade(body: GradeIn, user: User = Depends(get_current_user),
          db: Session = Depends(get_db)):
    """作业自动批改：对提交的代码打分并给出问题、建议与参考优化代码。

    权限：需登录。参数：body 为 GradeIn（problem 题目、language 语言、
    code 代码、course_id 可选关联课程，不存在返回 404）。
    降级逻辑：先调真实大模型，返回带数值型 total 才直接采用其结果
    （source="llm"）；否则走下方规则批改（source="rule-mock"）——
    Python 代码先用 ast 做语法检查与结构分析（函数/循环嵌套/return 等），
    再算三维分数：正确性（语法与结构）、规范性（行长/注释/命名/缩进）、
    效率（嵌套循环等）；总分 = 正确性×0.5 + 规范×0.25 + 效率×0.25。
    落库（审计#13）：两种来源的结果都写入 GradeRecord，响应额外带
    record_id；学生可在历史中回看，教师可按课程查看。
    返回：{"total", "source", "dimensions", "issues", "suggestions",
    "optimized_code", "comment", "record_id"}（规则版）；代码为空返回 400。
    """
    code = body.code or ""
    if not code.strip():
        raise HTTPException(status_code=400, detail="代码不能为空")
    if body.course_id is not None and not db.get(Course, body.course_id):
        raise HTTPException(status_code=404, detail="关联课程不存在")
    # AI 降级判断点：llm 结果存在且 total 为数值才可信，否则落到规则批改
    llm = _llm(f"批改作业。题目：{body.problem}\n语言：{body.language}\n代码：\n{code}",
               {"total": "int", "dimensions": "dict", "issues": "list",
                "suggestions": "list", "optimized_code": "str"})
    if llm and isinstance(llm.get("total"), (int, float)):
        llm.setdefault("source", "llm")
        rec = _save_grade(db, user, body, llm)
        llm["record_id"] = rec.id
        return llm

    issues, suggestions = [], []
    # --- 正确性：先做语法编译检查 ---
    syntax_error = None
    tree = None
    if body.language.lower().startswith("python"):
        try:
            tree = ast.parse(code)
            compile(code, "<homework>", "exec")
        except SyntaxError as e:
            syntax_error = f"第 {e.lineno} 行语法错误：{e.msg}"
    correctness = 90 if not syntax_error else 25
    if syntax_error:
        issues.append(syntax_error)
        suggestions.append("先修复语法错误再提交：对照报错行检查括号、冒号与缩进。")
    if tree is not None:
        funcs = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
        loops = [n for n in ast.walk(tree) if isinstance(n, (ast.For, ast.While))]
        nested_loop = any(isinstance(inner, (ast.For, ast.While))
                          for node in loops if isinstance(node, (ast.For, ast.While))
                          for inner in ast.walk(node) if inner is not node
                          and isinstance(inner, (ast.For, ast.While)))
        has_return = any(isinstance(n, ast.Return) for n in ast.walk(tree))
        has_try = any(isinstance(n, ast.Try) for n in ast.walk(tree))
        if not funcs:
            correctness -= 10
            issues.append("代码没有封装成函数，难以复用与测试")
            suggestions.append("把核心逻辑封装成函数，用参数传入数据、return 返回结果。")
        if funcs and not has_return:
            correctness -= 8
            issues.append("函数没有 return 返回值，只能靠打印输出")
            suggestions.append("用 return 返回计算结果，打印只放在调用处，方便自动测试。")
        if "input(" not in code and "print(" not in code and not has_return:
            correctness -= 5
            issues.append("既无输入也无输出/返回值，无法验证运行结果")
        efficiency = 85
        if nested_loop:
            efficiency -= 20
            issues.append("存在嵌套循环，时间复杂度可能达到 O(n²)")
            suggestions.append("考虑用字典/集合做哈希查找，把嵌套循环降为一层（如两数之和用字典存已遍历值）。")
        if not loops and len(code) > 400:
            efficiency -= 5
    else:
        efficiency = 60 if not syntax_error else 30
        nested_loop = False
    # --- 规范性 ---
    style = 90
    long_lines = [i + 1 for i, ln in enumerate(code.splitlines()) if len(ln) > 100]
    if long_lines:
        style -= 8
        issues.append(f"第 {long_lines[:3]} 行超过 100 字符，可读性差")
        suggestions.append("把过长行拆开，遵循 PEP8 每行不超过 79~100 字符。")
    if "#" not in code:
        style -= 10
        issues.append("全文没有注释")
        suggestions.append("给函数加一行 docstring 说明用途、参数与返回值，关键步骤加简短注释。")
    bad_names = re.findall(r"\b(?:def|class)\s+([A-Z][A-Za-z0-9_]*)", code) \
        if body.language.lower().startswith("python") else []
    if bad_names:
        style -= 5
        issues.append(f"函数名 {bad_names} 使用了大驼峰，Python 函数应使用 snake_case")
    if "\t" in code:
        style -= 5
        issues.append("混用了 Tab 缩进")
        suggestions.append("统一用 4 个空格缩进，避免 Tab/空格混用。")
    if tree is not None and not has_try and "open(" in code:
        suggestions.append("文件操作建议用 with 语句并考虑异常处理，避免资源泄漏。")
    correctness = max(0, min(100, correctness))
    style = max(0, min(100, style))
    efficiency = max(0, min(100, efficiency))
    total = round(correctness * 0.5 + style * 0.25 + efficiency * 0.25)
    if not issues:
        issues.append("未发现明显问题，结构与写法基本规范")
    if not suggestions:
        suggestions.append("可以进一步补充单元测试与边界情况处理（如空输入）。")

    # 参考优化片段：提取学生函数名生成规范化骨架，否则给通用模板
    fname = None
    if tree is not None:
        fns = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
        fname = fns[0] if fns else None
    optimized = (
        f'def {fname or "solve"}(data):\n'
        '    """解题思路：先处理边界情况，再用合适的数据结构把复杂度降下来。"""\n'
        "    if not data:\n"
        "        return None  # 边界情况：空输入直接返回\n"
        "    seen = {}\n"
        "    for i, value in enumerate(data):\n"
        "        # TODO: 在此处写核心判断（示例为哈希查找骨架）\n"
        "        seen[value] = i\n"
        "    return seen\n"
    )
    result = {
        "total": total, "source": "rule-mock",
        "dimensions": {"correctness": correctness, "style": style,
                       "efficiency": efficiency},
        "issues": issues, "suggestions": suggestions,
        "optimized_code": optimized,
        "comment": ("整体已接近可用，先按问题列表逐条改再对照参考片段自测。"
                    if total >= 70 else "先把语法与结构问题解决，再谈优化。"),
    }
    rec = _save_grade(db, user, body, result)
    result["record_id"] = rec.id
    return result


# 接口：GET /api/ai/grade/history —— 需登录（只看自己的批改历史）
@router.get("/grade/history", response_model=list[GradeRecordOut])
def grade_history(user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """我的批改历史（最近 50 条，倒序）：刷新/换设备都能回看历次批改结果。"""
    recs = (db.query(GradeRecord).filter(GradeRecord.user_id == user.id)
            .order_by(GradeRecord.id.desc()).limit(50).all())
    return [_grade_record_out(r) for r in recs]


# 接口：GET /api/ai/grade/records —— teacher 或 admin（教学侧查看）
@router.get("/grade/records", response_model=list[GradeRecordOut])
def grade_records(course_id: Optional[int] = None,
                  user: User = Depends(require_roles("teacher", "admin")),
                  db: Session = Depends(get_db)):
    """教学侧批改记录（最近 100 条，倒序），可按课程筛选（审计#13）。

    数据范围：admin 看全部；teacher 只看自己名下课程的批改记录
    （未关联课程的记录教师不可见）。让「学生被批改过什么、得了多少分」
    在教学侧可见，作业闭环才算成立。
    """
    q = db.query(GradeRecord)
    if user.role == "teacher":
        profile = db.query(Teacher).filter(Teacher.user_id == user.id).first()
        my_course_ids = []
        if profile:
            my_course_ids = [c.id for c in db.query(Course.id).filter(
                Course.teacher_id == profile.id).all()]
        q = q.filter(GradeRecord.course_id.in_(my_course_ids))
    if course_id is not None:
        q = q.filter(GradeRecord.course_id == course_id)
    recs = q.order_by(GradeRecord.id.desc()).limit(100).all()
    return [_grade_record_out(r) for r in recs]


# ================= 4. 学习报告 =================

def _build_report(user: User, db: Session, period: str) -> dict:
    """辅助函数：汇总单个用户的学习数据生成报告（GET/POST /report 共用）。

    统计口径：period=week 取近 7 天、month 取近 30 天内更新过的学习记录
    算时长/完成数/平均进度/分类分布；薄弱点则看全量记录（进度<50%
    或 ≥7 天未更新且未完成）。summary 优先用大模型生成
    （source="llm"），不可用时用规则文案拼接（source="rule-mock"），
    其余统计字段两种模式完全一致。数据范围严格限定传入的 user 本人。
    """
    days = 7 if period == "week" else 30
    cutoff = datetime.now() - timedelta(days=days)
    all_records = db.query(LearnRecord).filter(LearnRecord.user_id == user.id).all()
    records = [r for r in all_records if (r.updated_at or r.created_at) >= cutoff]
    total_minutes = sum(r.study_minutes for r in records)
    completed = [r for r in records if r.progress >= 100]
    avg_progress = round(sum(r.progress for r in records) / len(records), 1) if records else 0

    cat_minutes: dict[str, int] = {}
    sys_count: dict[str, int] = {}
    for r in records:
        if not r.course:
            continue
        cat_minutes[r.course.category] = cat_minutes.get(r.course.category, 0) + r.study_minutes
        key = r.course.tech_system or "其他"
        sys_count[key] = sys_count.get(key, 0) + 1

    weak_points = []
    for r in all_records:  # 薄弱点看全量：进度低或长期停滞
        reasons = []
        if r.progress < 50:
            reasons.append(f"进度仅 {r.progress:.0f}%")
        last = r.updated_at or r.created_at
        if last and (datetime.now() - last).days >= 7 and r.progress < 100:
            reasons.append(f"已停滞 {(datetime.now() - last).days} 天未学习")
        if reasons:
            weak_points.append({"course_id": r.course_id,
                                "course_title": r.course.title if r.course else "",
                                "progress": r.progress,
                                "reason": "；".join(reasons)})
    weak_points.sort(key=lambda x: x["progress"])

    suggestions = []
    if weak_points:
        suggestions.append(f"优先补《{weak_points[0]['course_title']}》：{weak_points[0]['reason']}，"
                           "建议拆成每天 20 分钟的小节推进。")
    if total_minutes < 120:
        suggestions.append("本周期学习时长偏少，建议固定每天至少 30 分钟并在学完后更新进度。")
    if completed:
        suggestions.append(f"已完成 {len(completed)} 门课，可进入下一阶段课程或做认证冲刺。")
    if not suggestions:
        suggestions.append("保持当前节奏，建议每周用智能答疑复盘一次薄弱知识点。")

    llm = _llm(f"根据学习数据生成{period}学习报告：时长{total_minutes}分钟，"
               f"平均进度{avg_progress}%，薄弱点{weak_points}",
               {"summary": "str"})
    return {
        "period": period, "source": "llm" if llm and llm.get("summary") else "rule-mock",
        "generated_at": datetime.now(),
        "summary": (llm or {}).get("summary") or
                   f"本{'周' if period == 'week' else '月'}共学习 {total_minutes} 分钟，"
                   f"在学/已学 {len(records)} 门课程，平均进度 {avg_progress}%，"
                   f"完成 {len(completed)} 门。",
        "total_study_minutes": total_minutes,
        "course_count": len(records),
        "completed_count": len(completed),
        "avg_progress": avg_progress,
        "category_distribution": [{"name": k, "minutes": v}
                                  for k, v in sorted(cat_minutes.items(),
                                                     key=lambda x: -x[1])],
        "tech_system_distribution": [{"name": k, "count": v}
                                     for k, v in sorted(sys_count.items(),
                                                        key=lambda x: -x[1])],
        "progress_list": [{"course_id": r.course_id,
                           "course_title": r.course.title if r.course else "",
                           "progress": r.progress, "study_minutes": r.study_minutes}
                          for r in sorted(records, key=lambda x: -x.progress)],
        "weak_points": weak_points,
        "suggestions": suggestions,
        "note": "口径说明：学习时长取 learn_record.study_minutes（开始学习/更新进度时累计），"
                "周期按记录 updated_at 落在近 7 天(week)/30 天(month)内筛选；"
                "薄弱点按全量记录判定（进度<50% 或 ≥7 天未更新且未完成）。",
    }


# 接口：GET /api/ai/report —— 需登录
@router.get("/report")
def report_get(period: str = Query("week", pattern="^(week|month)$"),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """获取学习报告（查询版，与 POST 版逻辑相同）。

    权限：需登录；只统计当前用户自己的学习数据。
    参数：period 查询参数，week=周报 / month=月报，默认 week。
    返回：_build_report 的报告字典（见其 docstring 的统计口径）。
    """
    return _build_report(user, db, period)


# 接口：POST /api/ai/report —— 需登录
@router.post("/report")
def report_post(period: str = Query("week", pattern="^(week|month)$"),
                user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """生成学习报告（触发版，与 GET 版共用 _build_report 实现）。

    权限：需登录。参数：period 查询参数 week/month，默认 week。
    返回：同 GET /api/ai/report。
    """
    return _build_report(user, db, period)


# ================= 5. 数字人 AI 面试（阶段 D · 基础层） =================
# 基础层说明：出题/评估走 llm 优先、rule-mock 降级（同本文件其他 AI 功能）；
# 前端数字人形象为 CSS/SVG 头像 + 浏览器 SpeechSynthesis 朗读 + 可选语音识别。
# TODO(增强层)：接入付费数字人 API（如腾讯智影/硅基智能/火山引擎数字人）实现
# 真人口型视频流与实时语音对话；本层不接任何付费 API、不写真实 Key，
# 接口与数据结构（qa_json / score / report_text）保持不变即可平滑替换。

# 每场面试固定题数：5 题（自我介绍/基础技术/项目经历/职位相关/综合素质）
_INTERVIEW_TOTAL = 5

# 按方向区分的「基础技术 / 职位相关」题面与评分关键词
_DIRECTION_TECH = [
    (("后端", "python"), {
        "basic": "请说说 Python 中列表和字典的区别，并各举一个你实际用过的场景。",
        "basic_kw": ["列表", "字典", "有序", "键", "索引", "查找", "哈希"],
        "job": "后端开发中，如果一个接口响应很慢，你会从哪些方面排查和优化？",
        "job_kw": ["数据库", "索引", "缓存", "日志", "慢查询", "分页", "接口"],
    }),
    (("ai", "算法", "机器学习", "深度学习"), {
        "basic": "请解释一下什么是过拟合，以及在训练模型时你会用哪些方法缓解它？",
        "basic_kw": ["过拟合", "训练", "测试", "正则", "数据", "交叉验证", "早停"],
        "job": "如果一个模型离线指标很好、上线效果却变差，你会怎么定位问题？",
        "job_kw": ["数据分布", "特征", "线上", "监控", "样本", "版本", "回滚"],
    }),
    (("数据",), {
        "basic": "请说说 SQL 中 GROUP BY 和 JOIN 的作用，并举一个统计分析的例子。",
        "basic_kw": ["分组", "连接", "聚合", "统计", "表", "字段", "count"],
        "job": "拿到一份有大量缺失值和重复值的数据表，你的清洗流程是怎样的？",
        "job_kw": ["缺失", "重复", "异常", "填充", "去重", "校验", "清洗"],
    }),
    (("云", "运维"), {
        "basic": "请说说进程和线程的区别，以及容器（Docker）和虚拟机有什么不同。",
        "basic_kw": ["进程", "线程", "共享", "隔离", "镜像", "轻量", "内核"],
        "job": "线上服务突然不可用时，你的应急排查顺序是怎样的？",
        "job_kw": ["日志", "监控", "回滚", "进程", "端口", "资源", "告警"],
    }),
    (("前端",), {
        "basic": "请说说 Vue 组件之间有哪些通信方式，分别适合什么场景？",
        "basic_kw": ["props", "emit", "事件", "pinia", "状态", "父子", "provide"],
        "job": "一个页面首屏加载很慢，你会从哪些方面做性能优化？",
        "job_kw": ["懒加载", "压缩", "缓存", "分页", "图片", "请求", "打包"],
    }),
    (("测试",), {
        "basic": "请说说黑盒测试和白盒测试的区别，并举例说明等价类划分怎么用。",
        "basic_kw": ["黑盒", "白盒", "等价类", "边界", "用例", "覆盖", "输入"],
        "job": "开发说一个 Bug 复现不了，你会提供哪些信息、怎么推进它被修复？",
        "job_kw": ["复现", "步骤", "日志", "环境", "截图", "版本", "跟踪"],
    }),
]

_GENERIC_TECH = {
    "basic": "请说说你最熟悉的一项技术/工具是什么，你是怎么学会它的？",
    "basic_kw": ["学习", "练习", "项目", "文档", "调试", "总结"],
    "job": "你应聘的这个方向，你觉得自己目前最需要补强的能力是什么？打算怎么补？",
    "job_kw": ["计划", "学习", "练习", "项目", "时间", "目标"],
}


def _tech_for(direction: str) -> dict:
    """辅助函数：按方向关键词命中 _DIRECTION_TECH 的题面/关键词组，未命中用通用组。"""
    d = (direction or "").lower()
    for keys, spec in _DIRECTION_TECH:
        if any(k in d for k in keys):
            return spec
    return _GENERIC_TECH


def _mock_questions(direction: str, job: Job | None) -> list[dict]:
    """辅助函数：规则模拟出题——拼出固定结构的 5 道题。

    第 1/3/5 题为通用题面，第 2/4 题（基础技术/职位相关）按方向取
    _tech_for 的题面；每题都带 keywords 供规则评估时算覆盖度。
    绑定职位时自我介绍题会带上职位与公司提示。
    """
    tech = _tech_for(direction)
    job_hint = f"（目标职位：{job.title} · {job.company_name}）" if job else ""
    return [
        {"index": 1, "category": "自我介绍",
         "question": f"先做个自我介绍吧：你的专业背景、掌握的主要技能、以及为什么想应聘{direction}方向{job_hint}？",
         "keywords": ["专业", "技能", "项目", "学习", "熟悉", "会", "经验"]},
        {"index": 2, "category": "基础技术",
         "question": tech["basic"], "keywords": tech["basic_kw"]},
        {"index": 3, "category": "项目经历",
         "question": "介绍一个你做过的项目或课程设计：你负责什么、用了什么技术、遇到的最大困难是什么、最后怎么解决的？",
         "keywords": ["负责", "技术", "困难", "解决", "调试", "收获", "结果"]},
        {"index": 4, "category": "职位相关",
         "question": tech["job"], "keywords": tech["job_kw"]},
        {"index": 5, "category": "综合素质",
         "question": "如果入职后第一个月让你独立完成一个你没做过的任务，你会怎么安排学习和推进？",
         "keywords": ["计划", "学习", "文档", "请教", "拆解", "时间", "复盘"]},
    ]


def _eval_answer(question: dict, answer: str) -> tuple[int, str, str]:
    """规则模拟评估：关键词覆盖 + 长度 + 结构。返回 (分数, 评语, source)。"""
    llm = _llm(f"评估面试回答。问题：{question.get('question')}\n回答：{answer}",
               {"score": "int", "comment": "str"})
    if llm and isinstance(llm.get("score"), (int, float)):
        return max(0, min(100, int(llm["score"]))), str(llm.get("comment") or ""), "llm"

    text = (answer or "").strip()
    length = len(text)
    if length < 10:
        base, len_note = 30, "回答太短，几乎没有展开"
    elif length < 30:
        base, len_note = 50, "回答偏简略"
    elif length < 80:
        base, len_note = 65, "回答有基本内容"
    elif length < 160:
        base, len_note = 78, "回答比较充实"
    else:
        base, len_note = 85, "回答很充实"
    keywords = question.get("keywords") or []
    hit = [k for k in keywords if k.lower() in text.lower()]
    coverage = len(hit) / len(keywords) if keywords else 0
    kw_bonus = round(coverage * 15)
    # 无预置关键词时（LLM 出题未给关键词，审计#18）kw_bonus 恒为 0，
    # 只按长度+结构评分，并在评语里如实说明，不拿规则题库的词硬套
    structure_markers = ("首先", "其次", "最后", "第一", "第二", "例如", "比如",
                         "因为", "所以", "步骤", "总结", "然后")
    struct_bonus = min(8, sum(2 for m in structure_markers if m in text))
    score = max(0, min(100, base + kw_bonus + struct_bonus))
    comments = [len_note]
    if keywords:
        comments.append(f"关键点覆盖 {len(hit)}/{len(keywords)}"
                        + (f"（命中：{'、'.join(hit)}）" if hit else "，没有命中本题关键点"))
        missing = [k for k in keywords if k not in hit]
        if missing:
            comments.append(f"建议补充：{'、'.join(missing[:3])}等要点")
    else:
        comments.append("本题无预置评分关键词，按回答充实度与结构评分")
    if struct_bonus:
        comments.append("回答有条理（用到了结构化表达）")
    else:
        comments.append("建议用「首先/其次/最后」或举例让结构更清晰")
    return score, "；".join(comments) + "。", "rule-mock"


def _interview_suggestions(qa: list[dict], total: int) -> list[str]:
    """辅助函数：根据已评估的作答与总分生成复盘建议。

    逻辑：先指出得分最低的一题；答得过短（<50 字）的题单独点名；
    再按总分三档（<60 / <80 / ≥80）给一句总体建议；最后固定附一条
    规则模拟评估口径的说明，避免用户把分数当成真实面试结论。
    """
    tips = []
    if qa:
        weakest = min(qa, key=lambda q: q.get("score", 0))
        tips.append(f"最薄弱的是第 {weakest['index']} 题（{weakest['category']}，"
                    f"{weakest.get('score', 0)} 分）：{weakest.get('comment', '')}")
        short = [q for q in qa if len((q.get("answer") or "")) < 50]
        if short:
            tips.append(f"第 {'、'.join(str(q['index']) for q in short)} 题回答偏短，"
                        "建议每题至少讲清「结论 + 理由/步骤 + 例子」三段。")
    if total < 60:
        tips.append("总分偏低：先把 5 类题各准备一个可复用的素材（自我介绍稿、一个项目故事、技术题要点清单），再来二刷。")
    elif total < 80:
        tips.append("基础已有，二刷时重点补每道题的关键词覆盖，并给每个观点配一个具体例子。")
    else:
        tips.append("表现不错，保持这个结构；可以尝试换一个职位再练一场，检验迁移能力。")
    tips.append("提示：本报告为规则模拟评估口径（关键词覆盖/长度/结构），真实面试还会考察表达流畅度与追问深度。")
    return tips


def _load_interview(db: Session, user: User, session_id: str) -> InterviewRecord:
    """辅助函数：按 session_id（即面试记录 id 的字符串形式）加载面试记录。

    归属校验：记录不存在、id 非数字、或记录不属于当前用户，
    一律抛 404「面试会话不存在」，不泄露他人面试是否存在。
    """
    try:
        rid = int(session_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=404, detail="面试会话不存在")
    rec = db.get(InterviewRecord, rid)
    if not rec or rec.user_id != user.id:
        raise HTTPException(status_code=404, detail="面试会话不存在")
    return rec


def _interview_state(rec: InterviewRecord) -> dict:
    """辅助函数：把记录里 JSON 存放的面试状态（题目/作答/进度）解析成 dict。

    面试全程状态都存在 InterviewRecord.qa_json 一个字段里；
    JSON 损坏时返回空 dict，由调用方按「状态异常」处理，不让接口崩溃。
    """
    try:
        return json.loads(rec.qa_json or "{}")
    except json.JSONDecodeError:
        return {}


def _public_question(q: dict) -> dict:
    """辅助函数：题目对外视图——只给题号/类别/题面，剥掉 keywords 等评分内部字段。"""
    return {"index": q["index"], "category": q["category"], "question": q["question"]}


def _follow_up_question(q: dict) -> dict:
    """辅助函数：追问题面视图（作答触发追问与续答恢复共用同一文案，保证两处一致）。"""
    return {"index": q["index"], "category": q["category"],
            "question": f"这道题先别急着过，我追问一下：能结合一个具体例子再展开说说吗？原题是「{q['question']}」",
            "is_follow_up": True}


def _report_payload(rec: InterviewRecord, state: dict) -> dict:
    """辅助函数：组装面试报告返回体。

    总分口径：优先用记录上已落库的 rec.score；没有时按已评估题目的
    分数现场求平均。等级划分：≥85 优秀 / ≥70 良好 / ≥60 待提升 / 其余需加强。
    摘要会点名最强与最弱的题目类别，建议由 _interview_suggestions 生成。
    """
    qa = state.get("questions", [])
    done = [q for q in qa if q.get("score") is not None]
    total = rec.score if rec.score is not None else (
        round(sum(q["score"] for q in done) / len(done)) if done else 0)
    total = int(total)
    summary = "暂无已评估的作答。"
    if done:
        best = max(done, key=lambda q: q["score"])
        worst = min(done, key=lambda q: q["score"])
        summary = (f"本场面试共 {len(done)} 题，平均得分 {total} 分。"
                   f"最强项是第 {best['index']} 题（{best['category']}），"
                   f"建议优先复盘第 {worst['index']} 题（{worst['category']}）。")
    return {
        "session_id": str(rec.id), "record_id": rec.id,
        "job_id": rec.job_id, "job_title": state.get("job_title"),
        "direction": state.get("direction"),
        "status": rec.status, "source": state.get("source", "rule-mock"),
        "total_score": total,
        "level": ("优秀" if total >= 85 else "良好" if total >= 70
                  else "待提升" if total >= 60 else "需加强"),
        "summary": summary,
        "questions": [{"index": q["index"], "category": q["category"],
                       "question": q["question"], "answer": q.get("answer"),
                       "score": q.get("score"), "comment": q.get("comment")}
                      for q in qa],
        "suggestions": _interview_suggestions(done, total),
        "created_at": rec.created_at,
    }


# 接口：POST /api/ai/interview/start —— 需登录
@router.post("/interview/start")
def interview_start(body: InterviewStartIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """开始一场数字人 AI 面试：生成 5 道题并创建面试记录（状态「进行中」）。

    权限：需登录；记录归属当前用户。
    参数：body 为 InterviewStartIn（job_id 可选绑定职位、direction 可选方向）。
    方向确定顺序：传了 direction 以它为准；否则绑定职位时用职位的
    分类（缺失退到职位标题）；都没有则「通用」。职位不存在返回 404。
    降级逻辑：先调大模型出题，返回 ≥5 道才采用其题面（source="llm"，
    但评分关键词仍借用规则题的 keywords）；否则整套用 _mock_questions
    规则题（source="rule-mock"）。全场状态序列化进记录的 qa_json。
    返回：{"session_id", "record_id", "job_id", "job_title", "direction",
    "status", "source", "total_questions", "current_index", "question"}，
    question 只含第一题的公开视图（不带评分关键词）。
    """
    job = None
    if body.job_id:
        job = db.get(Job, body.job_id)
        if not job:
            raise HTTPException(status_code=404, detail="职位不存在")
    direction = (job.category or job.title) if job else (body.direction or "通用")
    if job and body.direction:
        direction = body.direction

    # AI 降级判断点：先备好规则题作底，llm 题目数量达标才整体替换题面
    llm = _llm(f"为{direction}方向生成5道面试题（自我介绍/基础技术/项目经历/职位相关/综合素质），"
               "每题以对象给出 {\"question\": 题面, \"keywords\": [3-6个评分关键词]}",
               {"questions": "list"})
    source = "rule-mock"
    questions = _mock_questions(direction, job)
    if llm and isinstance(llm.get("questions"), list) and len(llm["questions"]) >= 5:
        cats = ["自我介绍", "基础技术", "项目经历", "职位相关", "综合素质"]
        llm_qs = []
        for i, item in enumerate(llm["questions"][:_INTERVIEW_TOTAL]):
            text = item.get("question") if isinstance(item, dict) else str(item)
            if text:
                # 评分关键词必须由模型随题面一并给出（审计#18：此前借用规则题
                # 关键词，与 LLM 题面脱节会让降级评估打分失真）；缺失或不足 3 个
                # 则置空，该题评估时只按长度/结构打分并在评语中说明
                kws = item.get("keywords") if isinstance(item, dict) else None
                kws = [str(k).strip() for k in kws if str(k).strip()] \
                    if isinstance(kws, list) else []
                llm_qs.append({"index": i + 1, "category": cats[i],
                               "question": str(text),
                               "keywords": kws if len(kws) >= 3 else []})
        if len(llm_qs) == _INTERVIEW_TOTAL:
            questions, source = llm_qs, "llm"

    state = {"direction": direction,
             "job_title": f"{job.title} · {job.company_name}" if job else None,
             "source": source, "current_index": 1,
             "questions": [{**q, "answer": None, "score": None, "comment": None,
                            "follow_up_asked": False, "follow_up_pending": False}
                           for q in questions]}
    rec = InterviewRecord(user_id=user.id, job_id=job.id if job else None,
                          status="进行中", qa_json=json.dumps(state, ensure_ascii=False))
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return {"session_id": str(rec.id), "record_id": rec.id,
            "job_id": rec.job_id, "job_title": state["job_title"],
            "direction": direction, "status": rec.status, "source": source,
            "total_questions": _INTERVIEW_TOTAL, "current_index": 1,
            "question": _public_question(state["questions"][0])}


# 接口：POST /api/ai/interview/answer —— 需登录
@router.post("/interview/answer")
def interview_answer(body: InterviewAnswerIn, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """提交当前题作答：即时评估，并推进到追问/下一题/结束出报告。

    权限：需登录；会话必须属于当前用户（_load_interview 校验）。
    参数：body 为 InterviewAnswerIn（session_id、answer 回答文本）。
    流程与状态流转：回答为空 400；面试已「已完成」再答 400；
    若当前题处于追问待答状态，本次作答按「原答 40% + 追问答 60%」
    合并计分；普通作答得分 <55 且本题还没追问过时，不推进进度、
    先返回一道追问（follow_up=True）；答完第 5 题则把记录置为
    「已完成」、落库总分与报告文本，并随响应返回完整报告。
    每步状态都回写 qa_json 后提交，保证刷新/重进可续答。
    返回：{"session_id", "finished", "follow_up", "current_index",
    "total_questions", "evaluation", "question"|"report"}。
    """
    answer = (body.answer or "").strip()
    if not answer:
        raise HTTPException(status_code=400, detail="回答不能为空")
    rec = _load_interview(db, user, body.session_id)
    if rec.status == "已完成":
        raise HTTPException(status_code=400, detail="本场面试已结束，请查看报告或重新开始")
    state = _interview_state(rec)
    questions = state.get("questions", [])
    idx = state.get("current_index", 1)
    if not questions or idx < 1 or idx > len(questions):
        raise HTTPException(status_code=400, detail="面试状态异常，请重新开始")
    cur = questions[idx - 1]

    if cur.get("follow_up_pending"):
        # 追问作答：与原答合并评估（原答 40% + 追问答 60%）
        fu_score, fu_comment, source = _eval_answer(cur, answer)
        merged = round((cur.get("score") or 0) * 0.4 + fu_score * 0.6)
        cur["answer"] = f"{cur.get('answer') or ''}\n【追问补充】{answer}"
        cur["score"] = merged
        cur["comment"] = f"{cur.get('comment') or ''} 追问补充后综合 {merged} 分：{fu_comment}"
        cur["follow_up_pending"] = False
        evaluation = {"score": merged, "comment": cur["comment"], "source": source}
    else:
        score, comment, source = _eval_answer(cur, answer)
        cur["answer"], cur["score"], cur["comment"] = answer, score, comment
        evaluation = {"score": score, "comment": comment, "source": source}
        # 本题得分偏低且还没追问过：给一次追问机会（不计入 5 题进度）
        if score < 55 and not cur.get("follow_up_asked"):
            cur["follow_up_asked"] = True
            cur["follow_up_pending"] = True
            state["source"] = source
            rec.qa_json = json.dumps(state, ensure_ascii=False)
            db.commit()
            return {"session_id": str(rec.id), "finished": False, "follow_up": True,
                    "current_index": idx, "total_questions": _INTERVIEW_TOTAL,
                    "evaluation": evaluation,
                    "question": _follow_up_question(cur)}

    # 进入下一题或结束
    if idx >= _INTERVIEW_TOTAL:
        done = [q for q in questions if q.get("score") is not None]
        total = round(sum(q["score"] for q in done) / len(done)) if done else 0
        rec.status = "已完成"
        rec.score = float(total)
        state["source"] = source
        rec.qa_json = json.dumps(state, ensure_ascii=False)
        report = _report_payload(rec, state)
        rec.report_text = report["summary"] + "\n建议：\n" + "\n".join(
            f"- {s}" for s in report["suggestions"])
        db.commit()
        return {"session_id": str(rec.id), "finished": True, "follow_up": False,
                "current_index": idx, "total_questions": _INTERVIEW_TOTAL,
                "evaluation": evaluation, "report": report}

    state["current_index"] = idx + 1
    state["source"] = source
    rec.qa_json = json.dumps(state, ensure_ascii=False)
    db.commit()
    return {"session_id": str(rec.id), "finished": False, "follow_up": False,
            "current_index": idx + 1, "total_questions": _INTERVIEW_TOTAL,
            "evaluation": evaluation,
            "question": _public_question(questions[idx])}


# 接口：GET /api/ai/interview/history —— 需登录
@router.get("/interview/history")
def interview_history(user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    """我的面试历史列表（按记录 id 倒序，最新在前）。

    权限：需登录；数据范围严格限定当前用户。
    返回：每场的 session_id/record_id、职位、方向、状态、总分、创建时间。
    """
    recs = (db.query(InterviewRecord).filter(InterviewRecord.user_id == user.id)
            .order_by(InterviewRecord.id.desc()).all())
    out = []
    for rec in recs:
        state = _interview_state(rec)
        out.append({"session_id": str(rec.id), "record_id": rec.id,
                    "job_id": rec.job_id, "job_title": state.get("job_title"),
                    "direction": state.get("direction"), "status": rec.status,
                    "score": rec.score, "created_at": rec.created_at})
    return out


# 接口：GET /api/ai/interview/{session_id}/state —— 需登录（续答恢复用，审计#17）
@router.get("/interview/{session_id}/state")
def interview_state(session_id: str, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)):
    """读取一场面试的当前状态，供中断后恢复续答（审计#17）。

    权限：需登录；会话必须属于当前用户（_load_interview 校验）。
    背景：每步作答的状态本来就回写在 qa_json 里，此前缺的只是读取入口，
    前端只能让用户整场重开。现在返回：当前题（追问待答时返回追问题面）、
    已答题的得分/评语摘要、进度与方向信息；已完成的场次 question 为空。
    """
    rec = _load_interview(db, user, session_id)
    state = _interview_state(rec)
    questions = state.get("questions", [])
    idx = state.get("current_index", 1)
    payload = {
        "session_id": str(rec.id), "record_id": rec.id,
        "job_id": rec.job_id, "job_title": state.get("job_title"),
        "direction": state.get("direction"), "status": rec.status,
        "source": state.get("source", "rule-mock"),
        "total_questions": _INTERVIEW_TOTAL, "current_index": idx,
        "answered": [{"index": q["index"], "category": q["category"],
                      "score": q.get("score"), "comment": q.get("comment")}
                     for q in questions if q.get("score") is not None],
        "question": None, "follow_up": False,
    }
    if rec.status != "已完成" and 1 <= idx <= len(questions):
        cur = questions[idx - 1]
        if cur.get("follow_up_pending"):
            payload["question"] = _follow_up_question(cur)
            payload["follow_up"] = True
        else:
            payload["question"] = _public_question(cur)
    return payload


# 接口：GET /api/ai/interview/{session_id}/report —— 需登录
@router.get("/interview/{session_id}/report")
def interview_report(session_id: str, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """查看一场已完成面试的报告（逐题得分/评语、总分、等级、复盘建议）。

    权限：需登录；会话必须属于当前用户。面试未结束（状态非「已完成」）
    返回 400。返回体由 _report_payload 组装。
    """
    rec = _load_interview(db, user, session_id)
    if rec.status != "已完成":
        raise HTTPException(status_code=400, detail="面试尚未结束，完成全部 5 题后再查看报告")
    return _report_payload(rec, _interview_state(rec))
