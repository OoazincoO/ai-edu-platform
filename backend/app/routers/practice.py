"""实训课模块（路由前缀 /api/practice，项目列表挂 /api/courses 下）。

四阶段状态机（学生进度按阶段折算，决策 3）：
  选项目 → 设计方案 → 电路与程序 → 提交作品（done）
AI 检测只给增修意见、永不拦截（决策 2）：每阶段由学生本人点「确认无误」
才推进；项目只能由任课老师建（决策 1）；电路提交为三件套——预览图 +
EDA 源文件 + 网表文件，外加电路说明与 C 代码（决策 4）。
AI 来源如实标注 source=llm / rule-mock，与全站口径一致。
权限：学生只能操作本人记录（他人记录 404）；老师只能管自己名下课程。
"""
import json
import re
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import code_runner
from ..database import get_db
from ..models import (Course, LearnRecord, PracticeProject, PracticeRecord,
                      User)
from ..schemas import (PracticeDesignIn, PracticeFinalIn, PracticeImplementIn,
                       PracticeProjectIn, PracticeScoreIn)
from ..security import get_current_user
from .ai import _llm
from .courses import assert_course_owner, get_course_or_404
from .teaching import check_course_visible
from .uploads import UPLOAD_ROOT

router = APIRouter(prefix="/api/practice", tags=["实训课"])
course_router = APIRouter(prefix="/api/courses", tags=["实训课"])


# ---------------- 通用辅助 ----------------

def _history(r: PracticeRecord, action: str, detail: Optional[str] = None):
    """向实训记录的 history 追加一条留痕（只改字段，随调用方事务提交）。"""
    try:
        items = json.loads(r.history) if r.history else []
    except Exception:
        items = []
    items.append({"at": datetime.now().isoformat(timespec="seconds"),
                  "action": action, "detail": detail})
    r.history = json.dumps(items, ensure_ascii=False)


def _progress_of(r: PracticeRecord) -> int:
    """按阶段折算进度（决策 3）：选项目 10 / 方案已交 25 / 方案已确认 45 /
    电路程序已交 60 / 已确认 80 / 作品已交 100。"""
    if r.stage == "done":
        return 100
    if r.stage == "final":
        return 80
    if r.stage == "implement":
        return 60 if r.circuit_netlist_url else 45
    return 25 if r.design_text else 10


def _sync_progress(db: Session, r: PracticeRecord):
    """把阶段进度写回学习记录（只升不降；无学习记录时 select 已拦截，此处兜底跳过）。"""
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == r.student_id,
        LearnRecord.course_id == r.course_id).first()
    if not rec:
        return
    p = _progress_of(r)
    if p > (rec.progress or 0):
        rec.progress = float(p)
    rec.status = "已完成" if (rec.progress or 0) >= 100 else "学习中"


def record_out(r: PracticeRecord) -> dict:
    """实训记录序列化：JSON 文本字段解析回结构，history 一并下发供前端展示留痕。"""
    def _loads(text):
        try:
            return json.loads(text) if text else None
        except Exception:
            return None
    return {
        "id": r.id, "course_id": r.course_id, "student_id": r.student_id,
        "student_name": (r.student.nickname or r.student.username) if r.student else None,
        "project_id": r.project_id,
        "project_title": r.project.title if r.project else None,
        "stage": r.stage,
        "design_text": r.design_text,
        "design_feedback": _loads(r.design_feedback),
        "design_source": r.design_source,
        "design_confirmed_at": r.design_confirmed_at,
        "circuit_preview_url": r.circuit_preview_url,
        "circuit_source_url": r.circuit_source_url,
        "circuit_netlist_url": r.circuit_netlist_url,
        "circuit_desc": r.circuit_desc,
        "code_text": r.code_text,
        "impl_feedback": _loads(r.impl_feedback),
        "impl_source": r.impl_source,
        "impl_confirmed_at": r.impl_confirmed_at,
        "final_files": _loads(r.final_files) or [],
        "final_note": r.final_note,
        "teacher_score": r.teacher_score,
        "teacher_comment": r.teacher_comment,
        "history": _loads(r.history) or [],
        "created_at": r.created_at, "updated_at": r.updated_at,
    }


def project_out(p: PracticeProject) -> dict:
    return {
        "id": p.id, "course_id": p.course_id, "title": p.title,
        "level": p.level, "source_type": p.source_type, "year": p.year,
        "description": p.description, "deliverables": p.deliverables,
        "sort": p.sort, "created_at": p.created_at,
    }


def _get_record_or_404(db: Session, rid: int) -> PracticeRecord:
    r = db.get(PracticeRecord, rid)
    if not r:
        raise HTTPException(status_code=404, detail="实训记录不存在")
    return r


def _get_own_record_or_404(db: Session, user: User, rid: int) -> PracticeRecord:
    """学生操作入口：记录不是本人的一律 404，不泄露他人实训进度。"""
    r = _get_record_or_404(db, rid)
    if r.student_id != user.id:
        raise HTTPException(status_code=404, detail="实训记录不存在")
    return r


def _assert_practice_course(db: Session, user: User, course_id: int) -> Course:
    """老师侧项目管理入口：课程须存在、为实训课、且归属校验通过。"""
    course = get_course_or_404(db, course_id)
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能管理实训项目")
    assert_course_owner(db, user, course)
    if course.kind != "practice":
        raise HTTPException(status_code=400, detail="该课程不是实训课，不能添加实训项目")
    return course


# ---------------- 实训项目（老师建、学生选） ----------------

@course_router.get("/{course_id}/practice/projects", response_model=dict)
def list_projects(course_id: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """项目列表：报名学生 / 任课老师 / admin 可见（范围外统一 404）。"""
    get_course_or_404(db, course_id)
    check_course_visible(db, user, course_id)
    items = (db.query(PracticeProject)
             .filter(PracticeProject.course_id == course_id)
             .order_by(PracticeProject.sort, PracticeProject.id).all())
    return {"total": len(items), "items": [project_out(p) for p in items]}


@course_router.post("/{course_id}/practice/projects", response_model=dict)
def create_project(course_id: int, body: PracticeProjectIn,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """新建实训项目：仅课程所属老师 / admin（决策 1，学生只能选不能建）。"""
    _assert_practice_course(db, user, course_id)
    p = PracticeProject(course_id=course_id, title=body.title, level=body.level,
                        source_type=body.source_type, year=body.year,
                        description=body.description,
                        deliverables=body.deliverables, sort=body.sort or 1)
    db.add(p)
    db.commit()
    db.refresh(p)
    return project_out(p)


@router.put("/projects/{pid}", response_model=dict)
def update_project(pid: int, body: PracticeProjectIn,
                   user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    p = db.get(PracticeProject, pid)
    if not p:
        raise HTTPException(status_code=404, detail="实训项目不存在")
    _assert_practice_course(db, user, p.course_id)
    for f in ("title", "level", "source_type", "year", "description",
              "deliverables", "sort"):
        setattr(p, f, getattr(body, f))
    db.commit()
    db.refresh(p)
    return project_out(p)


@router.delete("/projects/{pid}", response_model=dict)
def delete_project(pid: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    p = db.get(PracticeProject, pid)
    if not p:
        raise HTTPException(status_code=404, detail="实训项目不存在")
    _assert_practice_course(db, user, p.course_id)
    if db.query(PracticeRecord).filter(PracticeRecord.project_id == pid).first():
        raise HTTPException(status_code=400, detail="已有学生选定该项目，不能删除")
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.post("/projects/{pid}/select", response_model=dict)
def select_project(pid: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """学生选定项目：须已报名该课（有学习记录或已支付订单）；重复选返回已有记录。"""
    if user.role != "student":
        raise HTTPException(status_code=403, detail="只有学生可以选实训项目")
    p = db.get(PracticeProject, pid)
    if not p:
        raise HTTPException(status_code=404, detail="实训项目不存在")
    from .teaching import enrolled_course_ids
    if p.course_id not in enrolled_course_ids(db, user):
        raise HTTPException(status_code=400,
                            detail="请先加入该课程（完成报名/兑换）后再选择实训项目")
    rec = db.query(PracticeRecord).filter(
        PracticeRecord.student_id == user.id,
        PracticeRecord.course_id == p.course_id).first()
    if rec:
        if rec.project_id != pid and rec.stage != "design":
            raise HTTPException(status_code=400, detail="已进入后续阶段，不能更换项目")
        if rec.project_id != pid:
            rec.project_id = pid
            _history(rec, "select_project", p.title)
            _sync_progress(db, rec)
            db.commit()
            db.refresh(rec)
        return record_out(rec)
    rec = PracticeRecord(course_id=p.course_id, student_id=user.id,
                         project_id=pid, stage="design")
    _history(rec, "select_project", p.title)
    db.add(rec)
    db.flush()
    _sync_progress(db, rec)
    db.commit()
    db.refresh(rec)
    return record_out(rec)


@router.get("/my/{course_id}", response_model=dict)
def my_record(course_id: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    """学生本人某课的实训记录；未选项目时返回 200 空态，避免前端预取 404 噪声。"""
    rec = db.query(PracticeRecord).filter(
        PracticeRecord.student_id == user.id,
        PracticeRecord.course_id == course_id).first()
    return {"record": record_out(rec) if rec else None}


# ---------------- 阶段一：设计方案 ----------------

@router.post("/records/{rid}/design", response_model=dict)
def submit_design(rid: int, body: PracticeDesignIn,
                  user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """提交/修改设计方案：实训未完成前均可改（改后建议重新 AI 检测）。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage == "done":
        raise HTTPException(status_code=400, detail="实训已完成，不能再修改方案")
    r.design_text = body.design_text
    _history(r, "submit_design")
    _sync_progress(db, r)
    db.commit()
    db.refresh(r)
    return record_out(r)


_DESIGN_CHECKS = [
    ("主控选型", ["主控", "单片机", "mcu", "stm32", "esp32", "esp8266", "芯片",
                  "stc", "at89", "atmega", "arduino", "gd32", "ch32"]),
    ("模块划分", ["模块", "组成", "架构", "子系统", "单元", "框图"]),
    ("接口与供电", ["接口", "供电", "电源", "电压", "gpio", "串口", "uart",
                    "i2c", "spi", "adc", "pwm", "总线"]),
    ("预期指标", ["指标", "精度", "响应", "功耗", "性能", "误差", "量程", "分辨率"]),
]


def _design_rule_feedback(text: str) -> dict:
    """规则检测（无大模型时）：按要点清单核查方案完整性，只给增修建议不拦截。"""
    low = (text or "").lower()
    checks, suggestions = [], []
    for name, kws in _DESIGN_CHECKS:
        ok = any(k in low for k in kws)
        checks.append({"item": name, "ok": ok,
                       "tip": "" if ok else f"方案中未明确提及「{name}」，建议补充说明"})
        if not ok:
            suggestions.append(f"补充「{name}」相关内容")
    if len(text or "") < 200:
        suggestions.append("方案篇幅偏短（不足 200 字），建议展开各模块的设计细节与选型理由")
    missing = [c["item"] for c in checks if not c["ok"]]
    summary = ("方案要点较完整，可结合下列建议继续完善后确认。"
               if not missing else
               f"方案尚缺 {len(missing)} 个要点（{'、'.join(missing)}），建议增修后再确认。")
    return {"summary": summary, "checks": checks, "suggestions": suggestions}


@router.post("/records/{rid}/design/review", response_model=dict)
def review_design(rid: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """方案 AI 检测：大模型可用时给总评+增修建议，否则规则清单核查；
    意见仅供参考，不改变 stage（是否确认由学生拍板，决策 2）。"""
    r = _get_own_record_or_404(db, user, rid)
    if not (r.design_text or "").strip():
        raise HTTPException(status_code=400, detail="请先提交设计方案再进行 AI 检测")
    project = db.get(PracticeProject, r.project_id) if r.project_id else None
    llm = _llm(
        "请评审一份单片机综合设计课程的学生项目设计方案，只输出 JSON。\n"
        f"项目：{project.title if project else '（未命名）'}\n"
        f"项目要求：{project.description if project else ''}\n"
        f"学生方案：\n{r.design_text}\n"
        "从主控选型、模块划分、接口与供电、预期指标四方面评审，"
        "给出 summary（总评）、verdict（基本可行 / 建议增修）、"
        "suggestions（增修建议，字符串数组，具体可执行）。",
        {"summary": "str", "verdict": "str", "suggestions": "list"})
    if llm and llm.get("summary"):
        feedback = {"summary": llm.get("summary"), "verdict": llm.get("verdict"),
                    "suggestions": llm.get("suggestions") or []}
        source = "llm"
    else:
        feedback = _design_rule_feedback(r.design_text)
        source = "rule-mock"
    r.design_feedback = json.dumps(feedback, ensure_ascii=False)
    r.design_source = source
    _history(r, "design_review", source)
    db.commit()
    return {"feedback": feedback, "source": source}


@router.post("/records/{rid}/design/confirm", response_model=dict)
def confirm_design(rid: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """学生确认方案无误 → 进入实现阶段（拍板权在学生，决策 2）。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage != "design":
        raise HTTPException(status_code=400, detail="当前不在设计方案阶段")
    if not (r.design_text or "").strip():
        raise HTTPException(status_code=400, detail="请先提交设计方案")
    r.stage = "implement"
    r.design_confirmed_at = datetime.now()
    _history(r, "design_confirm")
    _sync_progress(db, r)
    db.commit()
    db.refresh(r)
    return record_out(r)


# ---------------- 阶段二：电路与程序 ----------------

def _read_upload_text(url: Optional[str]) -> Optional[str]:
    """按上传 URL 读回落盘文件文本（仅限本平台 uploads/practice 目录，防路径穿越）。"""
    if not url:
        return None
    path = UPLOAD_ROOT / "practice" / Path(url).name
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return None


def _parse_netlist(text: Optional[str]) -> dict:
    """网表文本解析：统计元件标号、检查 GND 与电源网络（启发式，非电气仿真）。"""
    if text is None:
        return {"readable": False, "component_count": 0, "designators": [],
                "has_gnd": False, "power_nets": [],
                "note": "网表文件无法读取（文件不存在或已失效），未能解析"}
    designators = sorted(set(re.findall(r"\b([A-Z]{1,3}\d{1,3})\b", text)))
    power = sorted({m.upper() for m in re.findall(
        r"\b(VCC|VDD|VBAT|VIN|3V3|5V)\b|\+3\.3V|\+5V", text, re.I) if m})
    return {"readable": True, "component_count": len(designators),
            "designators": designators[:60],
            "has_gnd": bool(re.search(r"\bGND\b|接地", text)),
            "power_nets": power, "note": ""}


_MCU_KEYWORDS = ["stm32", "esp32", "esp8266", "at89", "stc", "msp430", "atmega",
                 "arduino", "gd32", "ch32", "hc32", "nrf5", "cc2530", "51单片机"]


def _extract_part_keywords(text: str) -> list:
    """从设计方案提取主控/关键器件关键词：已知型号词 + 形如 STM32F103 的型号 token。"""
    low = (text or "").lower()
    found = {kw for kw in _MCU_KEYWORDS if kw in low}
    for m in re.findall(r"[A-Za-z]{2,}\d[A-Za-z0-9]{2,}", text or ""):
        found.add(m.lower())
    return sorted(found)


_STD_C_HEADERS = {"stdio.h", "stdlib.h", "string.h", "stdint.h", "stdbool.h",
                  "math.h", "ctype.h", "limits.h", "stdarg.h", "assert.h",
                  "stddef.h", "inttypes.h", "float.h", "errno.h", "time.h"}


def _code_compile_check(code: str) -> dict:
    """C 代码主机编译验证：含 MCU 厂商头文件时如实标注跳过，否则 gcc -fsyntax-only。"""
    includes = re.findall(r"#\s*include\s*[<\"]([^>\"]+)[>\"]", code or "")
    vendor = [h for h in includes if h.lower() not in _STD_C_HEADERS]
    if vendor:
        return {"status": "skipped",
                "detail": f"代码包含目标板头文件（{'、'.join(vendor)}），主机环境无对应"
                          "工具链，已跳过编译验证（静态安全检查已执行）",
                "vendor_headers": vendor}
    gcc = shutil.which("gcc")
    if not gcc:
        return {"status": "unavailable", "detail": "服务器未安装 gcc，无法做语法编译验证"}
    with tempfile.TemporaryDirectory(prefix="edu-practice-") as td:
        src = Path(td) / "main.c"
        src.write_text(code or "", encoding="utf-8")
        try:
            proc = subprocess.run([gcc, "-fsyntax-only", str(src)],
                                  capture_output=True, text=True, timeout=10)
        except subprocess.TimeoutExpired:
            return {"status": "timeout", "detail": "编译验证超时，已停止"}
    if proc.returncode == 0:
        return {"status": "ok", "detail": "gcc -fsyntax-only 语法检查通过"}
    err = (proc.stderr or "").strip().splitlines()
    return {"status": "error",
            "detail": "语法检查未通过：" + "；".join(err[:3])}


@router.post("/records/{rid}/implement", response_model=dict)
def submit_implement(rid: int, body: PracticeImplementIn,
                     user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """提交电路三件套 + 电路说明 + C 代码：须处于实现阶段（方案已确认）。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage != "implement":
        raise HTTPException(status_code=400,
                            detail="当前不在电路与程序阶段（须先确认设计方案无误）")
    r.circuit_preview_url = body.circuit_preview_url
    r.circuit_source_url = body.circuit_source_url
    r.circuit_netlist_url = body.circuit_netlist_url
    r.circuit_desc = body.circuit_desc
    r.code_text = body.code_text
    _history(r, "submit_implement")
    _sync_progress(db, r)
    db.commit()
    db.refresh(r)
    return record_out(r)


@router.post("/records/{rid}/implement/review", response_model=dict)
def review_implement(rid: int, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """实现阶段检测：网表解析 + 与方案一致性 + C 代码静态检查/语法验证
    （+ 大模型可用时结合电路说明给总评）。意见仅供参考，不改变 stage。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage != "implement":
        raise HTTPException(status_code=400, detail="当前不在电路与程序阶段")
    if not r.circuit_netlist_url:
        raise HTTPException(status_code=400, detail="请先提交电路三件套与 C 代码再检测")
    netlist_text = _read_upload_text(r.circuit_netlist_url)
    netlist = _parse_netlist(netlist_text)
    haystack = ((netlist_text or "") + "\n" + (r.circuit_desc or "")).lower()
    keywords = _extract_part_keywords(r.design_text or "")
    found = [k for k in keywords if k in haystack]
    missing = [k for k in keywords if k not in haystack]
    issues = code_runner.check_code(r.code_text or "", "C")
    compile_check = _code_compile_check(r.code_text or "")
    suggestions = []
    if netlist["readable"] and not netlist["has_gnd"]:
        suggestions.append("网表中未检出 GND 网络，请确认地线连接后重新导出网表")
    if netlist["readable"] and not netlist["power_nets"]:
        suggestions.append("网表中未检出明确的电源网络（VCC/VDD 等），请确认供电网络命名")
    for k in missing:
        suggestions.append(f"设计方案提到的「{k}」未在网表/电路说明中出现，请核对是否漏画或型号不一致")
    for it in issues:
        suggestions.append(f"C 代码第 {it['line']} 行：{it['message']}")
    if compile_check["status"] == "error":
        suggestions.append(compile_check["detail"])
    summary = (f"网表解析：共 {netlist['component_count']} 个元件标号，"
               f"GND {'已检出' if netlist['has_gnd'] else '未检出'}，"
               f"电源网络 {len(netlist['power_nets'])} 个；"
               f"方案器件一致性：{len(found)}/{len(keywords)} 个关键词对上；"
               f"C 代码静态检查 {len(issues)} 个问题，编译验证：{compile_check['status']}。")
    source = "rule-mock"
    llm = _llm(
        "请评审单片机课程学生提交的电路与程序实现，只输出 JSON。\n"
        f"电路说明：{r.circuit_desc or '（无）'}\n"
        f"自动检测摘要：{summary}\n"
        f"网表元件标号：{netlist['designators']}\n"
        "结合说明与检测结果给出 summary（总评）与 suggestions（增修建议，字符串数组），"
        "不要编造检测摘要之外的电路细节。",
        {"summary": "str", "suggestions": "list"})
    if llm and llm.get("summary"):
        summary = llm["summary"]
        suggestions = list(llm.get("suggestions") or []) + suggestions
        source = "llm"
    feedback = {"netlist": netlist,
                "consistency": {"keywords": keywords, "found": found, "missing": missing},
                "code_check": {"issues": issues, "compile": compile_check},
                "summary": summary, "suggestions": suggestions}
    r.impl_feedback = json.dumps(feedback, ensure_ascii=False)
    r.impl_source = source
    _history(r, "implement_review", source)
    db.commit()
    return {"feedback": feedback, "source": source}


@router.post("/records/{rid}/implement/confirm", response_model=dict)
def confirm_implement(rid: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    """学生确认电路与程序无误 → 进入作品提交阶段（决策 2）。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage != "implement":
        raise HTTPException(status_code=400, detail="当前不在电路与程序阶段")
    if not r.circuit_netlist_url:
        raise HTTPException(status_code=400, detail="请先提交电路三件套与 C 代码")
    r.stage = "final"
    r.impl_confirmed_at = datetime.now()
    _history(r, "implement_confirm")
    _sync_progress(db, r)
    db.commit()
    db.refresh(r)
    return record_out(r)


# ---------------- 阶段三：提交作品 ----------------

@router.post("/records/{rid}/final", response_model=dict)
def submit_final(rid: int, body: PracticeFinalIn,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """提交最终作品（文件列表 + 说明）→ stage=done，进度 100。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage != "final":
        raise HTTPException(status_code=400,
                            detail="当前不在作品提交阶段（须先确认电路与程序无误）")
    r.final_files = json.dumps(body.files, ensure_ascii=False)
    r.final_note = body.note
    r.stage = "done"
    _history(r, "submit_final")
    _sync_progress(db, r)
    db.commit()
    db.refresh(r)
    return record_out(r)


# ---------------- 老师侧：查看与评分 ----------------

@router.get("/courses/{course_id}/records", response_model=dict)
def list_course_records(course_id: int, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """本课全部学生实训记录：任课老师 / admin 可见，学生禁止。"""
    course = get_course_or_404(db, course_id)
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能查看全班实训记录")
    assert_course_owner(db, user, course)
    recs = (db.query(PracticeRecord)
            .filter(PracticeRecord.course_id == course_id)
            .order_by(PracticeRecord.updated_at.desc()).all())
    return {"total": len(recs), "items": [record_out(r) for r in recs]}


@router.post("/records/{rid}/score", response_model=dict)
def score_record(rid: int, body: PracticeScoreIn,
                 user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """教师给最终作品打分+评语：须作品已提交（stage=done）。"""
    r = _get_record_or_404(db, rid)
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能评分")
    assert_course_owner(db, user, get_course_or_404(db, r.course_id))
    if r.stage != "done":
        raise HTTPException(status_code=400, detail="学生尚未提交最终作品，不能评分")
    r.teacher_score = body.score
    r.teacher_comment = body.comment
    _history(r, "teacher_score", f"{body.score}")
    db.commit()
    db.refresh(r)
    return record_out(r)
