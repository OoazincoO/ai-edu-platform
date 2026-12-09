"""实训课模块（路由前缀 /api/practice，项目列表挂 /api/courses 下）。

四阶段状态机（学生进度按阶段折算，决策 3）：
  选项目 → 设计方案 → 电路与程序 → 提交作品（done）
AI 检测只给增修意见、永不拦截（决策 2）：每阶段由学生本人点「确认无误」
才推进；项目只能由任课老师建（决策 1）；电路提交为三件套——预览图 +
EDA 源文件 + 网表文件，外加电路说明与 C 代码（决策 4）。
项目选定即锁定（决策 5）：任何接口都不能直接改选；学生如需更换须提交
更换申请（PracticeChangeRequest），由任课老师审批，批准时才切换项目并
把阶段重置回 design，旧提交保留在 history 留痕里。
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
from ..models import (Course, LearnRecord, PracticeChangeRequest,
                      PracticeProject, PracticeRecord, User)
from ..schemas import (PracticeChangeRequestIn, PracticeChangeReviewIn,
                       PracticeDesignIn, PracticeFinalIn, PracticeImplementIn,
                       PracticeProjectIn, PracticeScoreIn)
from ..security import get_current_user
from .ai import _llm
from .courses import assert_course_owner, get_course_or_404, my_teacher_profile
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


def _sync_progress(db: Session, r: PracticeRecord, force: bool = False):
    """把阶段进度写回学习记录（默认只升不降；force=True 时按当前阶段强制写回，
    供更换项目批准后的阶段重置用——进度须随阶段回落到 10；
    无学习记录时 select 已拦截，此处兜底跳过）。"""
    rec = db.query(LearnRecord).filter(
        LearnRecord.user_id == r.student_id,
        LearnRecord.course_id == r.course_id).first()
    if not rec:
        return
    p = _progress_of(r)
    if force or p > (rec.progress or 0):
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
        "design_file_url": r.design_file_url,
        "design_feedback": _loads(r.design_feedback),
        "design_source": r.design_source,
        "design_confirmed_at": r.design_confirmed_at,
        "circuit_preview_url": r.circuit_preview_url,
        "circuit_source_url": r.circuit_source_url,
        "circuit_netlist_url": r.circuit_netlist_url,
        "circuit_desc": r.circuit_desc,
        "code_text": r.code_text,
        "code_archive_url": r.code_archive_url,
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
    if db.query(PracticeChangeRequest).filter(
            PracticeChangeRequest.to_project_id == pid,
            PracticeChangeRequest.status == "pending").first():
        raise HTTPException(status_code=400,
                            detail="该项目是待审批更换申请的目标项目，不能删除")
    db.delete(p)
    db.commit()
    return {"ok": True}


@router.post("/projects/{pid}/select", response_model=dict)
def select_project(pid: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """学生选定项目：须已报名该课（有学习记录或已支付订单）。
    选定即锁定（决策 5）：已有记录时同项目重复选幂等返回；选其他项目一律
    拒绝并提示走更换申请审批，本接口绝不直接改 project_id。"""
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
        if rec.project_id != pid:
            raise HTTPException(
                status_code=400,
                detail="项目已选定并锁定，不能直接更改；如需更换，请提交更换申请，待老师审批通过后生效")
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
    r.design_file_url = body.design_file_url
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


def _extract_design_file(url: Optional[str]) -> dict:
    """提取方案文件正文：.md/.txt 按文本直读，.pdf 用 pypdf，.docx 用
    python-docx；.doc 老格式、文件缺失或解析失败一律如实降级
    （parsed=False + 说明），绝不假装读过。路径映射与 _read_upload_text
    一致：UPLOAD_ROOT/practice/<文件名>（防路径穿越，只取文件名部分）。"""
    if not url:
        return {"url": None, "parsed": False, "text": "", "note": ""}
    path = UPLOAD_ROOT / "practice" / Path(url).name
    ext = path.suffix.lower()
    base = {"url": url, "parsed": False, "text": ""}
    if not path.is_file():
        return {**base, "note": "方案文件已存档，但文件不存在或已失效，未能解析正文"}
    try:
        if ext in (".md", ".txt"):
            text = path.read_text(encoding="utf-8", errors="replace")
        elif ext == ".pdf":
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            text = "\n".join((p.extract_text() or "") for p in reader.pages)
        elif ext == ".docx":
            import docx
            document = docx.Document(str(path))
            parts = [p.text for p in document.paragraphs]
            for table in document.tables:
                for row in table.rows:
                    parts.extend(c.text for c in row.cells)
            text = "\n".join(parts)
        else:
            return {**base,
                    "note": "方案文件已存档，未能解析正文（.doc 老格式不支持正文提取）"}
    except Exception:
        return {**base, "note": "方案文件已存档，未能解析正文（文件读取或解析失败）"}
    text = (text or "").strip()
    if not text:
        return {**base, "note": "方案文件已存档，未能解析正文（未提取到文本内容）"}
    return {"url": url, "parsed": True, "text": text[:20000],
            "note": "已读取方案文件正文并纳入本次检测"}


@router.post("/records/{rid}/design/review", response_model=dict)
def review_design(rid: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """方案 AI 检测：大模型可用时给总评+增修建议，否则规则清单核查；
    有方案文件时尽量把文件正文一并纳入检测，解析不了则如实注明降级；
    意见仅供参考，不改变 stage（是否确认由学生拍板，决策 2）。"""
    r = _get_own_record_or_404(db, user, rid)
    if not (r.design_text or "").strip() and not r.design_file_url:
        raise HTTPException(status_code=400, detail="请先提交设计方案再进行 AI 检测")
    file_info = _extract_design_file(r.design_file_url)
    combined = (r.design_text or "").strip()
    if file_info["parsed"]:
        combined = (combined + "\n\n【方案文件正文】\n" + file_info["text"]).strip()
    project = db.get(PracticeProject, r.project_id) if r.project_id else None
    llm = _llm(
        "请评审一份单片机综合设计课程的学生项目设计方案，只输出 JSON。\n"
        f"项目：{project.title if project else '（未命名）'}\n"
        f"项目要求：{project.description if project else ''}\n"
        f"学生方案：\n{combined}\n"
        "从主控选型、模块划分、接口与供电、预期指标四方面评审，"
        "给出 summary（总评）、verdict（基本可行 / 建议增修）、"
        "suggestions（增修建议，字符串数组，具体可执行）。",
        {"summary": "str", "verdict": "str", "suggestions": "list"})
    if llm and llm.get("summary"):
        feedback = {"summary": llm.get("summary"), "verdict": llm.get("verdict"),
                    "suggestions": llm.get("suggestions") or []}
        source = "llm"
    else:
        feedback = _design_rule_feedback(combined)
        source = "rule-mock"
    if r.design_file_url:
        feedback["design_file"] = {"url": file_info["url"],
                                   "parsed": file_info["parsed"],
                                   "note": file_info["note"]}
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
    if not (r.design_text or "").strip() and not r.design_file_url:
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


_ARCHIVE_MAX_ENTRIES = 200               # zip 解包条目数上限
_ARCHIVE_MAX_BYTES = 20 * 1024 * 1024    # zip 解出总大小上限


def _archive_format(url: str) -> str:
    """按落盘文件名判定程序压缩包格式（上传命名保留原后缀；.tar.gz 落盘取到 .gz）。"""
    name = Path(url or "").name.lower()
    for suffix, fmt in ((".zip", "zip"), (".tar.gz", "tar.gz"), (".tgz", "tar.gz"),
                        (".rar", "rar"), (".7z", "7z"), (".tar", "tar"), (".gz", "gz")):
        if name.endswith(suffix):
            return fmt
    return "unknown"


def _extract_zip_sources(path: Path) -> dict:
    """安全解包 zip 并收集 .c/.h 源码：跳过绝对路径与含 .. 的穿越条目，
    条目数与解出总大小设上限；源码读回内存供静态/编译检查。
    返回 {"files": [源码相对路径], "sources": {路径: 文本}, "truncated": bool}"""
    import zipfile
    files, sources, total, entries, truncated = [], {}, 0, 0, False
    with zipfile.ZipFile(path) as zf:
        with tempfile.TemporaryDirectory(prefix="edu-archive-") as td:
            root = Path(td)
            for info in zf.infolist():
                if info.is_dir():
                    continue
                rel = info.filename.replace("\\", "/")
                parts = [p for p in rel.split("/") if p not in ("", ".")]
                if not parts or any(p == ".." for p in parts) or rel.startswith("/"):
                    continue  # 路径穿越条目直接跳过，不落盘
                entries += 1
                if entries > _ARCHIVE_MAX_ENTRIES or total + info.file_size > _ARCHIVE_MAX_BYTES:
                    truncated = True
                    break
                total += info.file_size
                dest = root.joinpath(*parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(zf.read(info))
                if rel.lower().endswith((".c", ".h")):
                    files.append(rel)
                    sources[rel] = dest.read_text(encoding="utf-8", errors="replace")
    return {"files": files, "sources": sources, "truncated": truncated}


def _check_code_archive(url: Optional[str]):
    """程序压缩包检测：返回 (code_archive 段, 静态检查 issues, 编译检查结果)。

    .zip 在线解析并对包内主 .c 文件复用既有静态检查与 gcc 语法验证；
    其余格式、文件缺失与解包失败一律如实降级——只存档、不做代码检查。"""
    fmt = _archive_format(url or "")
    base = {"format": fmt, "filename": Path(url or "").name}
    unavailable = {"status": "unavailable",
                   "detail": "程序以压缩包提交且未在线解析，未做编译验证"}
    if fmt != "zip":
        return ({**base, "parsed": False, "files": [],
                 "note": "程序压缩包已存档，该格式暂不支持在线解析，未做代码检查"},
                [], unavailable)
    path = UPLOAD_ROOT / "practice" / Path(url or "").name
    if not path.is_file():
        return ({**base, "parsed": False, "files": [],
                 "note": "程序压缩包文件不存在，无法解析，未做代码检查"},
                [], unavailable)
    try:
        extracted = _extract_zip_sources(path)
    except Exception as e:
        return ({**base, "parsed": False, "files": [],
                 "note": f"程序压缩包解包失败（{e}），未做代码检查"},
                [], unavailable)
    files, sources = extracted["files"], extracted["sources"]
    if not files:
        return ({**base, "parsed": True, "files": [],
                 "note": "压缩包已解析，但包内未发现 .c/.h 源码文件，未做代码检查"},
                [], {"status": "unavailable",
                     "detail": "压缩包内未发现 .c 源码，未做编译验证"})
    # 主 .c 文件：优先 main.c，其次内容最长的 .c；只有 .h 时取第一个源文件
    c_files = [f for f in files if f.lower().endswith(".c")]
    pool = c_files or files
    main_file = next((f for f in pool if Path(f).name.lower() == "main.c"),
                     max(pool, key=lambda f: len(sources.get(f, ""))))
    code = sources.get(main_file, "")
    issues = code_runner.check_code(code, "C")
    compile_check = _code_compile_check(code)
    note = (f"压缩包已解析，共 {len(files)} 个源码文件；"
            f"已对主文件 {main_file} 做静态检查与编译验证")
    if extracted["truncated"]:
        note += "（包内文件较多，超出上限部分未解析）"
    return ({**base, "parsed": True, "files": files, "main_file": main_file,
             "note": note}, issues, compile_check)


@router.post("/records/{rid}/implement", response_model=dict)
def submit_implement(rid: int, body: PracticeImplementIn,
                     user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """提交电路三件套 + 电路说明 + 程序（压缩包为现行形式，代码文本兼容）：
    须处于实现阶段（方案已确认）。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage != "implement":
        raise HTTPException(status_code=400,
                            detail="当前不在电路与程序阶段（须先确认设计方案无误）")
    r.circuit_preview_url = body.circuit_preview_url
    r.circuit_source_url = body.circuit_source_url
    r.circuit_netlist_url = body.circuit_netlist_url
    r.circuit_desc = body.circuit_desc
    if body.code_archive_url:
        r.code_archive_url = body.code_archive_url
    if body.code_text:
        r.code_text = body.code_text
    _history(r, "submit_implement")
    _sync_progress(db, r)
    db.commit()
    db.refresh(r)
    return record_out(r)


@router.post("/records/{rid}/implement/review", response_model=dict)
def review_implement(rid: int, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """实现阶段检测：网表解析 + 与方案一致性 + 程序检查（压缩包 .zip 解析
    包内源码做静态检查/语法验证，其余格式如实降级；旧记录查 code_text 正文）
    （+ 大模型可用时结合电路说明给总评）。意见仅供参考，不改变 stage。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage != "implement":
        raise HTTPException(status_code=400, detail="当前不在电路与程序阶段")
    if not r.circuit_netlist_url:
        raise HTTPException(status_code=400, detail="请先提交电路三件套与程序再检测")
    netlist_text = _read_upload_text(r.circuit_netlist_url)
    netlist = _parse_netlist(netlist_text)
    haystack = ((netlist_text or "") + "\n" + (r.circuit_desc or "")).lower()
    keywords = _extract_part_keywords(r.design_text or "")
    found = [k for k in keywords if k in haystack]
    missing = [k for k in keywords if k not in haystack]
    # 程序检查：现行形式为压缩包（.zip 在线解析，其余格式如实降级）；
    # 无压缩包时回退旧形式，对 code_text 正文做同样的静态/编译检查
    code_archive = None
    if r.code_archive_url:
        code_archive, issues, compile_check = _check_code_archive(r.code_archive_url)
    else:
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
    if code_archive:
        summary += f"程序压缩包（{code_archive['format']}）：{code_archive['note']}。"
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
                "code_archive": code_archive,
                "summary": summary, "suggestions": suggestions}
    r.impl_feedback = json.dumps(feedback, ensure_ascii=False)
    r.impl_source = source
    _history(r, "implement_review", source)
    db.commit()
    return {"feedback": feedback, "source": source}


@router.post("/records/{rid}/implement/confirm", response_model=dict)
def confirm_implement(rid: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    """学生确认电路与程序无误 → 进入作品提交阶段（决策 2）。

    门控：三件套齐 + 电路说明 + 程序（压缩包为现行形式；旧记录有 code_text
    正文亦放行，兼容存量数据）。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage != "implement":
        raise HTTPException(status_code=400, detail="当前不在电路与程序阶段")
    if not (r.circuit_preview_url and r.circuit_source_url and r.circuit_netlist_url):
        raise HTTPException(status_code=400, detail="请先提交完整的电路三件套（预览图/源文件/网表）")
    if not (r.circuit_desc or "").strip():
        raise HTTPException(status_code=400, detail="请先填写电路说明")
    if not r.code_archive_url and not (r.code_text or "").strip():
        raise HTTPException(status_code=400, detail="请先提交程序压缩包（源码工程打包）")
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


# ---------------- 阶段回退（学生主动返回上一步修改） ----------------

@router.post("/records/{rid}/rollback", response_model=dict)
def rollback_stage(rid: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    """学生主动回退恰好一阶修改上一阶段：implement→design、final→implement。

    回退只清目标阶段的确认时间（该阶段恢复可编辑、须重新确认才再推进），
    后续阶段已提交的内容一律保留不删；design（无可回退）与 done（已交
    作品完成实训）拒绝。进度按回退后的实际状态强制写回学习记录（允许回落）。"""
    r = _get_own_record_or_404(db, user, rid)
    if r.stage == "design":
        raise HTTPException(status_code=400,
                            detail="当前已在设计方案阶段，没有可回退的上一步")
    if r.stage == "done":
        raise HTTPException(status_code=400,
                            detail="作品已提交、实训已完成，无法回退（如需修改请联系老师）")
    if r.stage == "implement":
        r.stage = "design"
        r.design_confirmed_at = None
        target = "设计方案"
    elif r.stage == "final":
        r.stage = "implement"
        r.impl_confirmed_at = None
        target = "电路与程序"
    else:
        raise HTTPException(status_code=400, detail="当前阶段无法回退")
    _history(r, "rollback_stage", target)
    _sync_progress(db, r, force=True)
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


# ---------------- 项目更换申请与审批（决策 5） ----------------

def change_request_out(q: PracticeChangeRequest) -> dict:
    """更换申请序列化：带出学生/原项目/目标项目名称与记录当前阶段，供两端展示。"""
    r = q.record
    return {
        "id": q.id, "record_id": q.record_id,
        "course_id": r.course_id if r else None,
        "student_id": q.student_id,
        "student_name": (q.student.nickname or q.student.username) if q.student else None,
        "from_project_id": q.from_project_id,
        "from_project_title": q.from_project.title if q.from_project else None,
        "to_project_id": q.to_project_id,
        "to_project_title": q.to_project.title if q.to_project else None,
        "current_stage": r.stage if r else None,
        "reason": q.reason, "status": q.status,
        "reviewed_by": q.reviewed_by, "review_note": q.review_note,
        "created_at": q.created_at, "reviewed_at": q.reviewed_at,
    }


@router.post("/records/{rid}/change-requests", response_model=dict)
def create_change_request(rid: int, body: PracticeChangeRequestIn,
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    """学生提交更换申请：只落申请、不改记录任何状态（决策 5）。
    目标须为同课程其他项目；已有待审批申请时拒绝重复提交。"""
    r = _get_own_record_or_404(db, user, rid)
    if not r.project_id:
        raise HTTPException(status_code=400, detail="尚未选定项目，无需申请更换")
    target = db.get(PracticeProject, body.to_project_id)
    if not target:
        raise HTTPException(status_code=404, detail="目标项目不存在")
    if target.course_id != r.course_id:
        raise HTTPException(status_code=400, detail="目标项目不属于本课程")
    if target.id == r.project_id:
        raise HTTPException(status_code=400, detail="目标项目与当前已选定项目相同")
    pending = db.query(PracticeChangeRequest).filter(
        PracticeChangeRequest.record_id == r.id,
        PracticeChangeRequest.status == "pending").first()
    if pending:
        raise HTTPException(status_code=400,
                            detail="已有一条待审批的更换申请，请等待老师审批")
    q = PracticeChangeRequest(
        record_id=r.id, student_id=user.id, from_project_id=r.project_id,
        to_project_id=target.id, reason=body.reason.strip())
    db.add(q)
    _history(r, "change_project_request",
             f"{r.project.title if r.project else ''} → {target.title}")
    db.commit()
    db.refresh(q)
    return change_request_out(q)


@router.get("/change-requests", response_model=dict)
def list_change_requests(status: Optional[str] = None,
                         user: User = Depends(get_current_user),
                         db: Session = Depends(get_db)):
    """更换申请列表：学生只看自己的；老师只看自己名下课程的；admin 看全部。
    可按 status（pending/approved/rejected）过滤。"""
    q = db.query(PracticeChangeRequest)
    if user.role == "student":
        q = q.filter(PracticeChangeRequest.student_id == user.id)
    elif user.role == "teacher":
        profile = my_teacher_profile(db, user)
        if not profile:
            return {"total": 0, "items": []}
        course_ids = [cid for (cid,) in db.query(Course.id)
                      .filter(Course.teacher_id == profile.id).all()]
        rec_ids = [rid for (rid,) in db.query(PracticeRecord.id)
                   .filter(PracticeRecord.course_id.in_(course_ids)).all()] \
            if course_ids else []
        q = q.filter(PracticeChangeRequest.record_id.in_(rec_ids))
    if status:
        q = q.filter(PracticeChangeRequest.status == status)
    items = (q.order_by(PracticeChangeRequest.created_at.desc(),
                         PracticeChangeRequest.id.desc()).all())
    return {"total": len(items), "items": [change_request_out(x) for x in items]}


def _reset_record_for_project_change(db: Session, r: PracticeRecord,
                                     target: PracticeProject,
                                     note: Optional[str]):
    """批准更换时执行：切换项目、stage 重置回 design、清空方案/实现/作品各
    阶段的当前提交与评审字段（含教师评分），进度强制写回 10；旧内容仅保留
    在 history 留痕中，并追加一条更换记录。"""
    old_title = r.project.title if r.project else "（无）"
    r.project_id = target.id
    r.stage = "design"
    r.design_text = None
    r.design_file_url = None
    r.design_feedback = None
    r.design_source = None
    r.design_confirmed_at = None
    r.circuit_preview_url = None
    r.circuit_source_url = None
    r.circuit_netlist_url = None
    r.circuit_desc = None
    r.code_text = None
    r.impl_feedback = None
    r.impl_source = None
    r.impl_confirmed_at = None
    r.final_files = None
    r.final_note = None
    r.teacher_score = None
    r.teacher_comment = None
    detail = f"{old_title} → {target.title}"
    if note:
        detail += f"；审批备注：{note}"
    _history(r, "change_project_approved", detail)
    _sync_progress(db, r, force=True)


@router.post("/change-requests/{qid}/review", response_model=dict)
def review_change_request(qid: int, body: PracticeChangeReviewIn,
                          user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)):
    """老师审批更换申请：批准→切换项目并重置阶段；驳回→仅更新申请状态。
    非 pending 不可重复审批；学生无权审批；非本课老师按归属口径拒绝。"""
    q = db.get(PracticeChangeRequest, qid)
    if not q:
        raise HTTPException(status_code=404, detail="更换申请不存在")
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能审批更换申请")
    r = _get_record_or_404(db, q.record_id)
    assert_course_owner(db, user, get_course_or_404(db, r.course_id))
    if q.status != "pending":
        raise HTTPException(status_code=400, detail="该申请已处理，不能重复审批")
    q.reviewed_by = user.id
    q.review_note = body.note
    q.reviewed_at = datetime.now()
    if body.approved:
        target = db.get(PracticeProject, q.to_project_id)
        if not target:
            raise HTTPException(status_code=400, detail="目标项目已不存在，无法批准")
        q.status = "approved"
        _reset_record_for_project_change(db, r, target, body.note)
    else:
        q.status = "rejected"
        _history(r, "change_project_rejected", body.note)
    db.commit()
    db.refresh(q)
    return change_request_out(q)
