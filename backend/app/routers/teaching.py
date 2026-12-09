"""作业及考试模块（路由前缀 /api/teaching）——独立模块，不归 AI 学习助手类目。

收录账号所参加课程内的全部作业与考试：
- 学生：只能看到自己已参加课程（学习记录/已支付订单）的作业与考试；
- 教师：管理自己名下课程的作业（布置/批改）与考试（组卷/成绩）；
- 管理员：不受课程范围限制。

含三块能力：
1. 课程作业：教师布置 → 学生提交（迟交标记）→ 教师批改（可调 AI 批改
   给建议分与评语，复用 AI 批改引擎（原 AI 学习助手批改功能已并入本模块），教师终审落分）。
2. 课程考试：教师组卷（单选/多选/判断，客观题）→ 学生作答 → 自动判分；
   题目答案不下发给未交卷学生。
3. 课程知识评估：学生学完全部章节后，AI 依据其考试、作业与完成数据
   生成掌握度评估（真实大模型优先，规则评估降级并如实标注来源）；
   学生在该课有实训记录时，实训表现作为第四来源纳入加权。
"""
import json
import re
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (Assignment, AssignmentSubmission, ChapterCompletion,
                      Course, CourseAssessment, CourseChapter, CourseOrder,
                      Exam, ExamAttempt, ExamQuestion, LearnRecord,
                      Notification, PracticeChangeRequest, PracticeRecord,
                      TeacherTodoState, User)
from ..schemas import (AssignmentIn, AssignmentSubmitIn, ExamIn, ExamSubmitIn,
                       GradeIn, GradeSubmissionIn, TodoStateIn)
from ..security import get_current_user
from .ai import _llm, grade as ai_grade_route
from .courses import assert_course_owner, my_teacher_profile

router = APIRouter(prefix="/api/teaching", tags=["作业及考试"])


# ---------------- 范围与通用辅助 ----------------

def enrolled_course_ids(db: Session, user: User) -> set:
    """学生已参加课程集合：学习记录 ∪ 已支付订单。"""
    ids = {r.course_id for r in db.query(LearnRecord).filter(LearnRecord.user_id == user.id)}
    ids |= {o.course_id for o in db.query(CourseOrder).filter(
        CourseOrder.user_id == user.id, CourseOrder.status == "已支付")}
    return ids


def _notify_course_students(db: Session, course: Course, kind: str, item_title: str):
    """新作业/新考试发布时，通知本课全部参加学生（学习记录 ∪ 已支付订单）。

    kind 取 assignment / exam，前端点击通知按 related_type 跳到
    「作业及考试」对应页签；related_id 存课程 id。同标题未读通知去重。
    只 flush 不 commit，随调用方事务一起提交。
    """
    uids = {r.user_id for r in db.query(LearnRecord).filter(LearnRecord.course_id == course.id)}
    uids |= {o.user_id for o in db.query(CourseOrder).filter(
        CourseOrder.course_id == course.id, CourseOrder.status == "已支付")}
    label = "作业" if kind == "assignment" else "考试"
    title = f"新{label}：{item_title}"
    content = f"课程《{course.title}》发布了新{label}「{item_title}」，请到「作业及考试」查看。"
    for uid in uids:
        exists = (db.query(Notification)
                  .filter(Notification.user_id == uid, Notification.type == "课程更新",
                          Notification.title == title, Notification.is_read == False)  # noqa: E712
                  .first())
        if exists:
            continue
        db.add(Notification(user_id=uid, type="课程更新", title=title, content=content,
                            related_type=kind, related_id=course.id))
    db.flush()


def visible_course_ids(db: Session, user: User):
    """当前账号在模块内可见的课程 id 集合；admin 返回 None 表示不限。"""
    if user.role == "admin":
        return None
    if user.role == "teacher":
        profile = my_teacher_profile(db, user)
        if not profile:
            return set()
        return {c.id for c in db.query(Course).filter(Course.teacher_id == profile.id)}
    return enrolled_course_ids(db, user)


def get_course_or_404(db: Session, course_id: int) -> Course:
    c = db.get(Course, course_id)
    if not c:
        raise HTTPException(status_code=404, detail="课程不存在")
    return c


def check_course_visible(db: Session, user: User, course_id: int):
    ids = visible_course_ids(db, user)
    if ids is not None and course_id not in ids:
        raise HTTPException(status_code=404, detail="课程不在你的参加范围内")


def assignment_out(db: Session, a: Assignment, user: User) -> dict:
    out = {
        "id": a.id, "course_id": a.course_id,
        "course_title": (db.get(Course, a.course_id).title if db.get(Course, a.course_id) else None),
        "title": a.title, "content": a.content,
        "deadline": a.deadline, "total_score": a.total_score,
        "grading_mode": a.grading_mode or "manual",
        "status": a.status, "created_by": a.created_by,
        "created_at": a.created_at,
    }
    if user.role == "student":
        sub = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == a.id,
            AssignmentSubmission.user_id == user.id).first()
        out["my_status"] = sub.status if sub else "未提交"
        out["my_score"] = sub.score if sub else None
        out["my_is_late"] = bool(sub.is_late) if sub else False
    else:
        out["submission_count"] = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == a.id).count()
        out["graded_count"] = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == a.id,
            AssignmentSubmission.status == "已批改").count()
    return out


def get_assignment_or_404(db: Session, aid: int) -> Assignment:
    a = db.get(Assignment, aid)
    if not a:
        raise HTTPException(status_code=404, detail="作业不存在")
    return a


# ---------------- 课程作业 ----------------

@router.post("/assignments", response_model=dict)
def create_assignment(body: AssignmentIn, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    """布置作业：教师限自己名下课程（admin 不限）。"""
    course = get_course_or_404(db, body.course_id)
    assert_course_owner(db, user, course)
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能布置作业")
    if body.grading_mode not in ("ai", "manual"):
        raise HTTPException(status_code=400, detail="批改方式只能是 ai（AI 自动批改）或 manual（教师手动批改）")
    a = Assignment(course_id=body.course_id, created_by=user.id, title=body.title,
                   content=body.content, deadline=body.deadline,
                   total_score=body.total_score or 100, status=body.status,
                   grading_mode=body.grading_mode)
    db.add(a)
    if a.status == 1:
        _notify_course_students(db, course, "assignment", a.title)
    db.commit()
    db.refresh(a)
    return assignment_out(db, a, user)


@router.get("/assignments", response_model=dict)
def list_assignments(course_id: Optional[int] = None,
                     user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """作业列表：按账号参加范围收录（学生仅见已发布、教师见自己课程全部）。"""
    ids = visible_course_ids(db, user)
    q = db.query(Assignment)
    if ids is not None:
        q = q.filter(Assignment.course_id.in_(ids)) if ids else q.filter(Assignment.id == -1)
    if course_id:
        check_course_visible(db, user, course_id)
        q = q.filter(Assignment.course_id == course_id)
    if user.role == "student":
        q = q.filter(Assignment.status == 1)
    items = q.order_by(Assignment.id.desc()).all()
    return {"total": len(items), "items": [assignment_out(db, a, user) for a in items]}


@router.get("/assignments/{aid}", response_model=dict)
def get_assignment(aid: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    a = get_assignment_or_404(db, aid)
    check_course_visible(db, user, a.course_id)
    if user.role == "student" and a.status != 1:
        raise HTTPException(status_code=404, detail="作业不存在")
    out = assignment_out(db, a, user)
    if user.role == "student":
        sub = db.query(AssignmentSubmission).filter(
            AssignmentSubmission.assignment_id == a.id,
            AssignmentSubmission.user_id == user.id).first()
        out["my_submission"] = submission_out(sub) if sub else None
    return out


@router.put("/assignments/{aid}", response_model=dict)
def update_assignment(aid: int, body: AssignmentIn,
                      user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    a = get_assignment_or_404(db, aid)
    course = get_course_or_404(db, a.course_id)
    assert_course_owner(db, user, course)
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能修改作业")
    was_status = a.status
    if body.grading_mode not in ("ai", "manual"):
        raise HTTPException(status_code=400, detail="批改方式只能是 ai（AI 自动批改）或 manual（教师手动批改）")
    a.title = body.title
    a.grading_mode = body.grading_mode
    a.content = body.content
    a.deadline = body.deadline
    a.total_score = body.total_score or 100
    a.status = body.status
    if was_status != 1 and a.status == 1:
        _notify_course_students(db, course, "assignment", a.title)
    db.commit()
    db.refresh(a)
    return assignment_out(db, a, user)


@router.delete("/assignments/{aid}", response_model=dict)
def delete_assignment(aid: int, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    a = get_assignment_or_404(db, aid)
    assert_course_owner(db, user, get_course_or_404(db, a.course_id))
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能删除作业")
    db.query(AssignmentSubmission).filter(
        AssignmentSubmission.assignment_id == a.id).delete()
    db.delete(a)
    db.commit()
    return {"ok": True}


def submission_out(s: AssignmentSubmission) -> dict:
    return {
        "id": s.id, "assignment_id": s.assignment_id, "user_id": s.user_id,
        "student_name": (s.user.nickname or s.user.username) if getattr(s, "user", None) else None,
        "content": s.content, "attachment_url": s.attachment_url,
        "is_late": bool(s.is_late), "status": s.status,
        "score": s.score, "comment": s.comment,
        "submitted_at": s.submitted_at, "graded_at": s.graded_at,
    }


@router.post("/assignments/{aid}/submit", response_model=dict)
def submit_assignment(aid: int, body: AssignmentSubmitIn,
                      user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)):
    """学生提交作业：批改前可覆盖重交；批改后锁定。截止后提交标记迟交。"""
    if user.role != "student":
        raise HTTPException(status_code=403, detail="只有学生可以提交作业")
    a = get_assignment_or_404(db, aid)
    check_course_visible(db, user, a.course_id)
    if a.status != 1:
        raise HTTPException(status_code=404, detail="作业不存在")
    if not (body.content or "").strip():
        raise HTTPException(status_code=400, detail="提交内容不能为空")
    sub = db.query(AssignmentSubmission).filter(
        AssignmentSubmission.assignment_id == a.id,
        AssignmentSubmission.user_id == user.id).first()
    late = bool(a.deadline and datetime.now() > a.deadline)
    if sub:
        if sub.status == "已批改":
            raise HTTPException(status_code=400, detail="作业已批改，不能再修改提交")
        sub.content = body.content
        sub.attachment_url = body.attachment_url
        sub.is_late = late
        sub.submitted_at = datetime.now()
    else:
        sub = AssignmentSubmission(assignment_id=a.id, user_id=user.id,
                                   content=body.content,
                                   attachment_url=body.attachment_url,
                                   is_late=late)
        db.add(sub)
    db.commit()
    db.refresh(sub)
    # AI 自动批改模式：提交即调批改引擎落分（教师之后仍可终审改分）
    if (a.grading_mode or "manual") == "ai":
        try:
            sug = _ai_suggest(db, user, a, sub.content or "")
            sub.score = sug["suggested_score"]
            sub.comment = sug["comment"]
            sub.status = "已批改"
            sub.graded_at = datetime.now()
            db.commit()
            db.refresh(sub)
        except Exception:
            db.rollback()  # 自动批改失败不连累提交本身，留待教师手动批改
    sub.user = user
    return submission_out(sub)


@router.get("/assignments/{aid}/submissions", response_model=dict)
def list_submissions(aid: int, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """提交名单：教师（课程归属）/管理员可见。"""
    a = get_assignment_or_404(db, aid)
    assert_course_owner(db, user, get_course_or_404(db, a.course_id))
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能查看提交名单")
    subs = (db.query(AssignmentSubmission)
            .filter(AssignmentSubmission.assignment_id == a.id)
            .order_by(AssignmentSubmission.submitted_at).all())
    for s in subs:  # 回填学生名
        s.user = db.get(User, s.user_id)
    return {"total": len(subs), "items": [submission_out(s) for s in subs]}


def get_submission_for_grading(db: Session, user: User, sid: int):
    sub = db.get(AssignmentSubmission, sid)
    if not sub:
        raise HTTPException(status_code=404, detail="提交记录不存在")
    a = get_assignment_or_404(db, sub.assignment_id)
    assert_course_owner(db, user, get_course_or_404(db, a.course_id))
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能批改作业")
    return sub, a


@router.post("/submissions/{sid}/grade", response_model=dict)
def grade_submission(sid: int, body: GradeSubmissionIn,
                     user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)):
    """教师批改落分：分数须在 [0, 满分] 内。"""
    sub, a = get_submission_for_grading(db, user, sid)
    if body.score < 0 or body.score > (a.total_score or 100):
        raise HTTPException(status_code=400, detail="分数超出范围")
    sub.score = body.score
    sub.comment = body.comment
    sub.status = "已批改"
    sub.graded_at = datetime.now()
    db.commit()
    db.refresh(sub)
    sub.user = db.get(User, sub.user_id)
    return submission_out(sub)


def _ai_suggest(db: Session, user: User, a: Assignment, content: str) -> dict:
    """调批改引擎给建议分与评语（引擎即原 AI 作业批改，现归作业及考试模块）。"""
    language = "Python" if re.search(r"\bdef |import |print\(|for .* in ", content or "") else "文本"
    result = ai_grade_route(
        GradeIn(problem=f"{a.title}\n{a.content or ''}", code=content or "",
                language=language, course_id=a.course_id),
        user=user, db=db)
    total100 = int(result.get("total") or 0)
    suggested = round(total100 / 100 * (a.total_score or 100))
    comment_parts = [result.get("comment") or ""]
    issues = result.get("issues") or []
    if issues:
        comment_parts.append("主要问题：" + "；".join(str(i) for i in issues[:3]))
    suggestions = result.get("suggestions") or []
    if suggestions:
        comment_parts.append("改进建议：" + "；".join(str(sg) for sg in suggestions[:2]))
    return {
        "suggested_score": suggested,
        "comment": "\n".join(p for p in comment_parts if p),
        "source": result.get("source", "rule-mock"),
        "raw_total": total100,
    }


@router.post("/submissions/{sid}/ai-grade", response_model=dict)
def ai_grade_submission(sid: int, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """AI 批改建议（手动批改模式下教师索要）：给出建议分与评语，
    不直接落分——教师确认或修改后走 grade 接口终审。"""
    sub, a = get_submission_for_grading(db, user, sid)
    return _ai_suggest(db, user, a, sub.content or "")



# ---------------- 课程考试 ----------------

def exam_out(db: Session, e: Exam, user: User, with_answers: bool = False) -> dict:
    total = sum(q.score or 0 for q in e.questions)
    out = {
        "id": e.id, "course_id": e.course_id,
        "course_title": (db.get(Course, e.course_id).title if db.get(Course, e.course_id) else None),
        "title": e.title, "description": e.description,
        "duration_minutes": e.duration_minutes, "deadline": e.deadline,
        "status": e.status,
        "created_by": e.created_by, "created_at": e.created_at,
        "question_count": len(e.questions), "total_score": total,
    }
    if user.role == "student":
        att = db.query(ExamAttempt).filter(
            ExamAttempt.exam_id == e.id, ExamAttempt.user_id == user.id).first()
        out["my_score"] = att.score if att else None
        out["attempted"] = att is not None
    else:
        out["attempt_count"] = db.query(ExamAttempt).filter(
            ExamAttempt.exam_id == e.id).count()
    if with_answers or user.role != "student":
        out["questions"] = [question_out(q, include_answer=True) for q in e.questions]
    else:
        out["questions"] = [question_out(q, include_answer=False) for q in e.questions]
    return out


def question_out(q: ExamQuestion, include_answer: bool) -> dict:
    out = {
        "id": q.id, "qtype": q.qtype, "content": q.content,
        "options": json.loads(q.options or "[]"), "score": q.score, "sort": q.sort,
    }
    if include_answer:
        out["answer"] = json.loads(q.answer or "[]")
    return out


def validate_questions(questions) -> list:
    """组卷校验：返回规范化后的题目字段列表，不合法抛 400。"""
    if not questions:
        raise HTTPException(status_code=400, detail="考试至少要有一道题目")
    out = []
    for i, q in enumerate(questions, 1):
        if q.qtype not in ("single", "multiple", "judge"):
            raise HTTPException(status_code=400, detail=f"第 {i} 题题型不合法")
        options = list(q.options or [])
        if q.qtype == "judge":
            options = ["正确", "错误"]
        if len(options) < 2:
            raise HTTPException(status_code=400, detail=f"第 {i} 题至少需要两个选项")
        if not q.answer:
            raise HTTPException(status_code=400, detail=f"第 {i} 题未设置正确答案")
        if any(not isinstance(x, int) or x < 0 or x >= len(options) for x in q.answer):
            raise HTTPException(status_code=400, detail=f"第 {i} 题答案下标越界")
        if q.qtype in ("single", "judge") and len(set(q.answer)) != 1:
            raise HTTPException(status_code=400, detail=f"第 {i} 题为单选/判断，只能有一个正确答案")
        out.append({
            "qtype": q.qtype, "content": q.content,
            "options": json.dumps(options, ensure_ascii=False),
            "answer": json.dumps(sorted(set(q.answer))),
            "score": q.score if q.score and q.score > 0 else 5,
            "sort": i,
        })
    return out


def get_exam_or_404(db: Session, eid: int) -> Exam:
    e = db.get(Exam, eid)
    if not e:
        raise HTTPException(status_code=404, detail="考试不存在")
    return e


@router.post("/exams", response_model=dict)
def create_exam(body: ExamIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """组卷：教师限自己名下课程；题目随卷保存。"""
    course = get_course_or_404(db, body.course_id)
    assert_course_owner(db, user, course)
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能组卷")
    qdefs = validate_questions(body.questions)
    e = Exam(course_id=body.course_id, created_by=user.id, title=body.title,
             description=body.description, duration_minutes=body.duration_minutes or 0,
             deadline=body.deadline, status=body.status)
    db.add(e)
    db.flush()
    for qd in qdefs:
        db.add(ExamQuestion(exam_id=e.id, **qd))
    if e.status == 1:
        _notify_course_students(db, course, "exam", e.title)
    db.commit()
    db.refresh(e)
    return exam_out(db, e, user, with_answers=True)


@router.get("/exams", response_model=dict)
def list_exams(course_id: Optional[int] = None,
               user: User = Depends(get_current_user),
               db: Session = Depends(get_db)):
    """考试列表：按账号参加范围收录（学生仅见已发布）。"""
    ids = visible_course_ids(db, user)
    q = db.query(Exam)
    if ids is not None:
        q = q.filter(Exam.course_id.in_(ids)) if ids else q.filter(Exam.id == -1)
    if course_id:
        check_course_visible(db, user, course_id)
        q = q.filter(Exam.course_id == course_id)
    if user.role == "student":
        q = q.filter(Exam.status == 1)
    items = q.order_by(Exam.id.desc()).all()
    return {"total": len(items),
            "items": [exam_out(db, e, user) for e in items]}


@router.get("/exams/{eid}", response_model=dict)
def get_exam(eid: int, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    """考试详情：学生版不含答案；教师/管理员含答案。

    截止 enforcement：已过 deadline 且学生尚未交卷时拒绝进入作答（403
    「考试已截止」）；已交卷学生的复盘进入不受影响（前端据 attempted 走
    复盘模式，答案仍不下发、成绩走 my-result）。
    """
    e = get_exam_or_404(db, eid)
    check_course_visible(db, user, e.course_id)
    if user.role == "student" and e.status != 1:
        raise HTTPException(status_code=404, detail="考试不存在")
    if (user.role == "student" and e.deadline and e.deadline < datetime.now()
            and not db.query(ExamAttempt).filter(
                ExamAttempt.exam_id == e.id,
                ExamAttempt.user_id == user.id).first()):
        raise HTTPException(status_code=403, detail="考试已截止")
    return exam_out(db, e, user)


@router.put("/exams/{eid}", response_model=dict)
def update_exam(eid: int, body: ExamIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    e = get_exam_or_404(db, eid)
    course = get_course_or_404(db, e.course_id)
    assert_course_owner(db, user, course)
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能修改考试")
    was_status = e.status
    qdefs = validate_questions(body.questions)
    e.title = body.title
    e.description = body.description
    e.duration_minutes = body.duration_minutes or 0
    e.deadline = body.deadline
    e.status = body.status
    if was_status != 1 and e.status == 1:
        _notify_course_students(db, course, "exam", e.title)
    db.query(ExamQuestion).filter(ExamQuestion.exam_id == e.id).delete()
    for qd in qdefs:
        db.add(ExamQuestion(exam_id=e.id, **qd))
    db.commit()
    db.refresh(e)
    return exam_out(db, e, user, with_answers=True)


@router.delete("/exams/{eid}", response_model=dict)
def delete_exam(eid: int, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    e = get_exam_or_404(db, eid)
    assert_course_owner(db, user, get_course_or_404(db, e.course_id))
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能删除考试")
    db.query(ExamAttempt).filter(ExamAttempt.exam_id == e.id).delete()
    db.query(ExamQuestion).filter(ExamQuestion.exam_id == e.id).delete()
    db.delete(e)
    db.commit()
    return {"ok": True}


@router.post("/exams/{eid}/submit", response_model=dict)
def submit_exam(eid: int, body: ExamSubmitIn,
                user: User = Depends(get_current_user),
                db: Session = Depends(get_db)):
    """交卷判分：客观题按答案集合全等计分；一人一场一次，重复交卷 400。"""
    if user.role != "student":
        raise HTTPException(status_code=403, detail="只有学生可以参加考试")
    e = get_exam_or_404(db, eid)
    check_course_visible(db, user, e.course_id)
    if e.status != 1:
        raise HTTPException(status_code=404, detail="考试不存在")
    if e.deadline and e.deadline < datetime.now():
        raise HTTPException(status_code=403, detail="考试已截止")
    existing = db.query(ExamAttempt).filter(
        ExamAttempt.exam_id == e.id, ExamAttempt.user_id == user.id).first()
    if existing:
        raise HTTPException(status_code=400, detail="已完成本场考试，不能重复交卷")
    answers = {str(k): [int(x) for x in v] for k, v in (body.answers or {}).items()}
    score = 0
    detail = []
    for q in e.questions:
        given = sorted(set(answers.get(str(q.id), [])))
        correct = json.loads(q.answer or "[]")
        got = q.score if given == correct else 0
        score += got
        detail.append({"question_id": q.id, "given": given,
                       "correct_answer": correct, "score": got,
                       "full_score": q.score})
    att = ExamAttempt(exam_id=e.id, user_id=user.id,
                      answers=json.dumps(answers), score=score)
    db.add(att)
    db.commit()
    db.refresh(att)
    return {"attempt_id": att.id, "score": score,
            "total_score": sum(q.score for q in e.questions),
            "detail": detail, "submitted_at": att.submitted_at}


@router.get("/exams/{eid}/my-result", response_model=dict)
def my_result(eid: int, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)):
    e = get_exam_or_404(db, eid)
    check_course_visible(db, user, e.course_id)
    att = db.query(ExamAttempt).filter(
        ExamAttempt.exam_id == e.id, ExamAttempt.user_id == user.id).first()
    if not att:
        raise HTTPException(status_code=404, detail="尚无作答记录")
    answers = json.loads(att.answers or "{}")
    detail = []
    for q in e.questions:
        given = sorted(set(answers.get(str(q.id), [])))
        correct = json.loads(q.answer or "[]")
        detail.append({"question_id": q.id, "content": q.content,
                       "qtype": q.qtype,
                       "options": json.loads(q.options or "[]"),
                       "given": given, "correct_answer": correct,
                       "score": q.score if given == correct else 0,
                       "full_score": q.score})
    return {"score": att.score,
            "total_score": sum(q.score for q in e.questions),
            "submitted_at": att.submitted_at, "detail": detail}


@router.get("/exams/{eid}/attempts", response_model=dict)
def list_attempts(eid: int, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """成绩名单：教师（课程归属）/管理员可见。"""
    e = get_exam_or_404(db, eid)
    assert_course_owner(db, user, get_course_or_404(db, e.course_id))
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能查看成绩名单")
    atts = (db.query(ExamAttempt).filter(ExamAttempt.exam_id == e.id)
            .order_by(ExamAttempt.score.desc()).all())
    items = []
    for att in atts:
        stu = db.get(User, att.user_id)
        items.append({"attempt_id": att.id, "user_id": att.user_id,
                      "student_name": (stu.nickname or stu.username) if stu else None,
                      "score": att.score, "submitted_at": att.submitted_at})
    return {"total": len(items),
            "total_score": sum(q.score for q in e.questions), "items": items}


# ---------------- 学生工作台：待办与错题本 ----------------

@router.get("/my-todos", response_model=dict)
def my_todos(user: User = Depends(get_current_user),
             db: Session = Depends(get_db)):
    """学生首页「今天的学习」：聚合本人参加课程内未提交的作业与未参加的考试。

    仅学生可用。作业与考试都带 deadline（可空）：有截止时间的按时间升序
    统一排序，无截止时间的排在最后。overdue 按当前时间与 deadline 比较
    得出（无 deadline 时恒为 False）。
    """
    if user.role != "student":
        raise HTTPException(status_code=403, detail="只有学生有学习待办")
    ids = enrolled_course_ids(db, user)
    if not ids:
        return {"total": 0, "items": []}
    now = datetime.now()
    items = []
    assignments = (db.query(Assignment)
                   .filter(Assignment.course_id.in_(ids), Assignment.status == 1)
                   .all())
    submitted_aids = {s.assignment_id for s in db.query(AssignmentSubmission).filter(
        AssignmentSubmission.user_id == user.id)}
    for a in assignments:
        if a.id in submitted_aids:
            continue
        course = db.get(Course, a.course_id)
        items.append({
            "type": "assignment", "id": a.id, "title": a.title,
            "course_id": a.course_id,
            "course_title": course.title if course else None,
            "deadline": a.deadline,
            "overdue": bool(a.deadline and a.deadline < now),
        })
    exams = (db.query(Exam)
             .filter(Exam.course_id.in_(ids), Exam.status == 1)
             .all())
    attempted_eids = {t.exam_id for t in db.query(ExamAttempt).filter(
        ExamAttempt.user_id == user.id)}
    for e in exams:
        if e.id in attempted_eids:
            continue
        course = db.get(Course, e.course_id)
        items.append({
            "type": "exam", "id": e.id, "title": e.title,
            "course_id": e.course_id,
            "course_title": course.title if course else None,
            "deadline": e.deadline,
            "overdue": bool(e.deadline and e.deadline < now),
        })
    # 按截止时间升序；无截止时间的排最后，同组保持查询原序
    items.sort(key=lambda x: (x["deadline"] is None, x["deadline"] or datetime.min))
    return {"total": len(items), "items": items}


@router.get("/my-wrong-questions", response_model=dict)
def my_wrong_questions(user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    """学生错题本：从本人全部考试作答中聚合答错的题目。

    ExamAttempt.answers 保存逐题作答 {question_id: [下标...]}，与题目现行
    answer 按集合全等比对（与判分口径一致），不等即错题。题目表没有解析
    字段，explanation 恒为 None，前端据此不展示解析区，不编造解析。
    """
    if user.role != "student":
        raise HTTPException(status_code=403, detail="只有学生有错题本")
    attempts = (db.query(ExamAttempt).filter(ExamAttempt.user_id == user.id)
                .order_by(ExamAttempt.submitted_at.desc()).all())
    items = []
    for att in attempts:
        exam = db.get(Exam, att.exam_id)
        if not exam:
            continue
        course = db.get(Course, exam.course_id)
        answers = json.loads(att.answers or "{}")
        for q in exam.questions:
            given = sorted(set(int(x) for x in answers.get(str(q.id), [])))
            correct = json.loads(q.answer or "[]")
            if given == correct:
                continue
            items.append({
                "question_id": q.id, "qtype": q.qtype, "content": q.content,
                "options": json.loads(q.options or "[]"),
                "my_answer": given, "correct_answer": correct,
                "score": q.score, "explanation": None,
                "course_id": exam.course_id,
                "course_title": course.title if course else None,
                "exam_id": exam.id, "exam_title": exam.title,
                "submitted_at": att.submitted_at,
            })
    return {"total": len(items), "items": items}


# ---------------- 教师工作台：教学待办 ----------------

TODO_TYPE_ORDER = {"change_request": 0, "grade": 1, "practice_grade": 2,
                   "deadline": 3, "warning": 4}
TODO_TYPES = ["change_request", "grade", "practice_grade", "deadline", "warning"]


def _student_name(db: Session, user_id: int) -> str:
    stu = db.get(User, user_id)
    return (stu.nickname or stu.username) if stu else "学生"


def _aggregate_teacher_todos(db: Session, user: User) -> list:
    """实时聚合教师五类待办（不落库，状态过滤在调用方按 TeacherTodoState 做）。

    数据范围：教师限自己名下课程，admin 不限（visible_course_ids 口径）。
    「临近截止」收未来 72 小时内到期的已发布作业与考试（两者 deadline
    口径一致）。每项带 sort_time 供统一排序，返回前由调用方剔除。
    """
    ids = visible_course_ids(db, user)  # None 表示不限（admin）
    now = datetime.now()
    items = []

    def in_scope(course_id: int) -> bool:
        return ids is None or course_id in ids

    def course_title(course_id: int):
        c = db.get(Course, course_id)
        return c.title if c else None

    # 1. 待审批更换申请（pending）
    changes = (db.query(PracticeChangeRequest)
               .filter(PracticeChangeRequest.status == "pending")
               .order_by(PracticeChangeRequest.created_at).all())
    for ch in changes:
        rec = db.get(PracticeRecord, ch.record_id)
        if not rec or not in_scope(rec.course_id):
            continue
        target = ch.to_project.title if ch.to_project else "目标项目"
        items.append({
            "todo_key": f"change_request:{ch.id}", "type": "change_request",
            "title": "待审批：实训项目更换申请",
            "detail": f"{_student_name(db, ch.student_id)} 申请更换为《{target}》"
                      f"：{ch.reason}",
            "course_id": rec.course_id, "course_title": course_title(rec.course_id),
            "ref_id": ch.id, "created_at": ch.created_at, "deadline": None,
            "jump": {"path": f"/practice/{rec.course_id}", "query": {}},
            "sort_time": ch.created_at or datetime.min,
        })

    # 2. 待批改作业（提交已落、score 为空）
    subs = (db.query(AssignmentSubmission)
            .filter(AssignmentSubmission.score.is_(None))
            .order_by(AssignmentSubmission.submitted_at).all())
    for s in subs:
        a = db.get(Assignment, s.assignment_id)
        if not a or not in_scope(a.course_id):
            continue
        items.append({
            "todo_key": f"grade:{s.id}", "type": "grade",
            "title": f"待批改：{a.title}",
            "detail": f"{_student_name(db, s.user_id)} 已提交"
                      + ("（迟交）" if s.is_late else ""),
            "course_id": a.course_id, "course_title": course_title(a.course_id),
            "ref_id": s.id, "created_at": s.submitted_at, "deadline": a.deadline,
            "jump": {"path": "/teaching",
                     "query": {"course_id": a.course_id, "tab": "assign"}},
            "sort_time": s.submitted_at or datetime.min,
        })

    # 3. 待评分实训（作品已提交、教师未评分）
    recs = (db.query(PracticeRecord)
            .filter(PracticeRecord.stage == "done",
                    PracticeRecord.teacher_score.is_(None))
            .order_by(PracticeRecord.updated_at).all())
    for r in recs:
        if not in_scope(r.course_id):
            continue
        proj = r.project.title if r.project else "实训项目"
        items.append({
            "todo_key": f"practice_grade:{r.id}", "type": "practice_grade",
            "title": f"待评分：{proj}",
            "detail": f"{_student_name(db, r.student_id)} 已提交作品，等待教师评分",
            "course_id": r.course_id, "course_title": course_title(r.course_id),
            "ref_id": r.id, "created_at": r.updated_at, "deadline": None,
            "jump": {"path": f"/practice/{r.course_id}", "query": {}},
            "sort_time": r.updated_at or datetime.min,
        })

    # 4. 临近截止（未来 72 小时内到期的已发布作业与考试，同一窗口口径）
    soon = (db.query(Assignment)
            .filter(Assignment.status == 1, Assignment.deadline.isnot(None),
                    Assignment.deadline > now,
                    Assignment.deadline <= now + timedelta(hours=72))
            .order_by(Assignment.deadline).all())
    for a in soon:
        if not in_scope(a.course_id):
            continue
        items.append({
            "todo_key": f"deadline:assignment:{a.id}", "type": "deadline",
            "title": f"临近截止：{a.title}",
            "detail": f"截止时间 {a.deadline:%Y-%m-%d %H:%M}",
            "course_id": a.course_id, "course_title": course_title(a.course_id),
            "ref_id": a.id, "created_at": a.created_at, "deadline": a.deadline,
            "jump": {"path": "/teaching",
                     "query": {"course_id": a.course_id, "tab": "assign"}},
            "sort_time": a.deadline,
        })
    soon_exams = (db.query(Exam)
                  .filter(Exam.status == 1, Exam.deadline.isnot(None),
                          Exam.deadline > now,
                          Exam.deadline <= now + timedelta(hours=72))
                  .order_by(Exam.deadline).all())
    for e in soon_exams:
        if not in_scope(e.course_id):
            continue
        items.append({
            "todo_key": f"deadline:exam:{e.id}", "type": "deadline",
            "title": f"临近截止：{e.title}",
            "detail": f"截止时间 {e.deadline:%Y-%m-%d %H:%M}",
            "course_id": e.course_id, "course_title": course_title(e.course_id),
            "ref_id": e.id, "created_at": e.created_at, "deadline": e.deadline,
            "jump": {"path": "/teaching",
                     "query": {"course_id": e.course_id, "tab": "exam"}},
            "sort_time": e.deadline,
        })

    # 5. 学情预警（按 课程×学生 聚合一条，命中规则拼接 detail）
    records = db.query(LearnRecord).all()
    records = [r for r in records if in_scope(r.course_id)]
    if records:
        done_pairs = {(c.user_id, c.course_id) for c in db.query(ChapterCompletion).all()}
        overdue_by = {}
        published = (db.query(Assignment)
                     .filter(Assignment.status == 1, Assignment.deadline.isnot(None),
                             Assignment.deadline < now).all())
        submitted_pairs = {(s.user_id, s.assignment_id)
                           for s in db.query(AssignmentSubmission).all()}
        for a in published:
            if not in_scope(a.course_id):
                continue
            for r in records:
                if r.course_id == a.course_id and (r.user_id, a.id) not in submitted_pairs:
                    overdue_by.setdefault((r.course_id, r.user_id), 0)
                    overdue_by[(r.course_id, r.user_id)] += 1
        failed_by = {}
        for att in db.query(ExamAttempt).all():
            exam = db.get(Exam, att.exam_id)
            if not exam or not in_scope(exam.course_id):
                continue
            total = sum(q.score or 0 for q in exam.questions)
            if total and att.score / total < 0.6:
                failed_by.setdefault((exam.course_id, att.user_id), []).append(exam.title)
        for r in records:
            parts = []
            if (r.user_id, r.course_id) not in done_pairs and (r.progress or 0) == 0:
                parts.append("尚未开始学习（0 章节完成）")
            n_over = overdue_by.get((r.course_id, r.user_id), 0)
            if n_over:
                parts.append(f"{n_over} 份作业已过截止仍未提交")
            for t in failed_by.get((r.course_id, r.user_id), []):
                parts.append(f"考试《{t}》未通过（得分率低于 60%）")
            if not parts:
                continue
            items.append({
                "todo_key": f"warning:{r.course_id}:{r.user_id}", "type": "warning",
                "title": f"学情预警：{_student_name(db, r.user_id)}",
                "detail": "；".join(parts),
                "course_id": r.course_id, "course_title": course_title(r.course_id),
                "ref_id": r.user_id, "created_at": r.created_at, "deadline": None,
                "jump": {"path": "/admin",
                         "query": {"learners_course": r.course_id}},
                "sort_time": r.created_at or datetime.min,
            })

    items.sort(key=lambda x: (TODO_TYPE_ORDER[x["type"]], x["sort_time"]))
    return items


@router.get("/teacher-todos", response_model=dict)
def teacher_todos(user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)):
    """教学待办：教师（admin 亦可）名下课程的待处理事项收件箱。

    五类来源实时聚合（更换申请/待批改/待评分实训/临近截止/学情预警），
    再按 TeacherTodoState 过滤：ignore 的长期隐藏，defer 未到期（24 小时）
    的暂不出现。counts 给出每类「应处理总数 total（过滤前）/ 可见数
    visible（过滤后）」，顶层 total 为可见条数。学生调用 403。
    """
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生没有教学待办")
    all_items = _aggregate_teacher_todos(db, user)
    states = {s.todo_key: s for s in db.query(TeacherTodoState).filter(
        TeacherTodoState.teacher_id == user.id)}
    now = datetime.now()

    def hidden(item) -> bool:
        st = states.get(item["todo_key"])
        if not st:
            return False
        if st.action == "ignore":
            return True
        return bool(st.action == "defer" and st.defer_until and st.defer_until > now)

    counts = {}
    visible = []
    for t in TODO_TYPES:
        group = [i for i in all_items if i["type"] == t]
        vis = [i for i in group if not hidden(i)]
        counts[t] = {"total": len(group), "visible": len(vis)}
        visible.extend(vis)
    visible.sort(key=lambda x: (TODO_TYPE_ORDER[x["type"]], x["sort_time"]))
    for i in visible:
        i.pop("sort_time", None)
    return {"total": len(visible), "counts": counts, "items": visible}


@router.post("/teacher-todos/state", response_model=dict)
def teacher_todo_state(body: TodoStateIn, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)):
    """待办状态操作：defer 延后 24 小时 / ignore 长期隐藏 / restore 撤销还原。

    仅 teacher/admin。状态按（操作者, todo_key）落 TeacherTodoState，
    restore 即删行（前端「撤销上一次」与批量撤销都走这里逐个还原）。
    """
    if user.role == "student":
        raise HTTPException(status_code=403, detail="学生不能操作教学待办")
    row = db.query(TeacherTodoState).filter(
        TeacherTodoState.teacher_id == user.id,
        TeacherTodoState.todo_key == body.todo_key).first()
    if body.action == "restore":
        if row:
            db.delete(row)
            db.commit()
        return {"ok": True, "todo_key": body.todo_key, "action": "restore",
                "defer_until": None}
    defer_until = datetime.now() + timedelta(hours=24) if body.action == "defer" else None
    if row:
        row.action = body.action
        row.defer_until = defer_until
    else:
        row = TeacherTodoState(teacher_id=user.id, todo_key=body.todo_key,
                               action=body.action, defer_until=defer_until)
        db.add(row)
    db.commit()
    db.refresh(row)
    return {"ok": True, "todo_key": body.todo_key, "action": row.action,
            "defer_until": row.defer_until}


# ---------------- 课程知识评估 ----------------

PRACTICE_STAGE_LABELS = {"design": "设计方案", "implement": "电路与程序",
                         "final": "待提交作品", "done": "已完成"}


def _practice_progress(rec: PracticeRecord) -> int:
    """实训进度百分比：与 practice.py 的 _progress_of 同口径（里程碑
    10/25/45/60/80/100）。practice 反向 import 本模块，不能直接引用，
    故在此镜像实现，两处须同步修改。注意不能用 LearnRecord.progress——
    它对普通学习按章节完成数折算，学完章节即 100，与实训进度无关。"""
    if rec.stage == "done":
        return 100
    if rec.stage == "final":
        return 80
    if rec.stage == "implement":
        return 60 if rec.circuit_netlist_url else 45
    return 25 if rec.design_text else 10


def _practice_source(db: Session, user: User, course: Course) -> Optional[dict]:
    """学生在该课的实训来源明细：无实训记录返回 None（评估走原三来源）。
    计分：教师已评分用教师评分，否则按实训进度百分比折算。"""
    rec = db.query(PracticeRecord).filter(
        PracticeRecord.student_id == user.id,
        PracticeRecord.course_id == course.id).first()
    if not rec:
        return None
    progress = _practice_progress(rec)
    scored = rec.teacher_score is not None
    return {
        "score": rec.teacher_score if scored else progress,
        "weight": 0.2,
        "stage": rec.stage,
        "stage_label": PRACTICE_STAGE_LABELS.get(rec.stage, rec.stage),
        "progress": progress,
        "teacher_score": rec.teacher_score,
        "teacher_comment": rec.teacher_comment,
        "scored_by_teacher": scored,
        "design_confirmed": rec.design_confirmed_at is not None,
        "impl_confirmed": rec.impl_confirmed_at is not None,
        "finished": rec.stage == "done",
        "project_title": rec.project.title if rec.project else None,
    }


def _assessment_rule(db: Session, user: User, course: Course) -> dict:
    """规则评估：用真实学习数据折算掌握度（无大模型时的降级路径）。
    来源与权重：无实训记录时保持原三来源（考试 0.5 / 作业 0.3 / 章节 0.2）；
    有实训记录时改四来源（考试 0.40 / 作业 0.25 / 章节 0.15 / 实训 0.20）。
    考试/作业无数据时不计入、其余权重按既有约定等比归一（与旧行为一致）。"""
    chapters = (db.query(CourseChapter).filter(CourseChapter.course_id == course.id)
                .order_by(CourseChapter.sort).all())
    done = {c.chapter_id for c in db.query(ChapterCompletion).filter(
        ChapterCompletion.user_id == user.id,
        ChapterCompletion.course_id == course.id)}
    exams = db.query(Exam).filter(Exam.course_id == course.id, Exam.status == 1).all()
    exam_scores = []
    for e in exams:
        att = db.query(ExamAttempt).filter(
            ExamAttempt.exam_id == e.id, ExamAttempt.user_id == user.id).first()
        if att:
            total = sum(q.score for q in e.questions) or 1
            exam_scores.append(att.score / total * 100)
    subs = (db.query(AssignmentSubmission)
            .join(Assignment, AssignmentSubmission.assignment_id == Assignment.id)
            .filter(Assignment.course_id == course.id,
                    AssignmentSubmission.user_id == user.id,
                    AssignmentSubmission.status == "已批改").all())
    assign_scores = [s.score / (db.get(Assignment, s.assignment_id).total_score or 100) * 100
                     for s in subs]
    practice = _practice_source(db, user, course)
    if practice:
        w_exam, w_assign, w_chapter = 0.40, 0.25, 0.15
    else:
        w_exam, w_assign, w_chapter = 0.5, 0.3, 0.2
    exam_avg = (sum(exam_scores) / len(exam_scores)) if exam_scores else None
    assign_avg = (sum(assign_scores) / len(assign_scores)) if assign_scores else None
    completion_rate = (len(done) / len(chapters) * 100) if chapters else 0
    parts = []
    if exam_avg is not None:
        parts.append((exam_avg, w_exam))
    if assign_avg is not None:
        parts.append((assign_avg, w_assign))
    parts.append((completion_rate, w_chapter))
    if practice:
        parts.append((practice["score"], practice["weight"]))
    wsum = sum(w for _, w in parts) or 1
    mastery = round(sum(v * w for v, w in parts) / wsum)
    chapter_mastery = []
    for idx, ch in enumerate(chapters):
        base = exam_scores[idx % len(exam_scores)] if exam_scores else completion_rate
        chapter_mastery.append({"chapter": ch.title,
                                "score": round(base) if ch.id in done else round(base * 0.4)})
    weaknesses = [c["chapter"] for c in chapter_mastery if c["score"] < 60]
    summary = (f"已完成全部 {len(chapters)} 章学习；考试均分 "
               f"{round(exam_avg) if exam_avg is not None else '—'}，"
               f"作业均分 {round(assign_avg) if assign_avg is not None else '—'}。")
    if practice:
        if practice["scored_by_teacher"]:
            summary += (f"实训项目已推进至「{practice['stage_label']}」阶段"
                        f"（进度 {practice['progress']}%），教师评分 "
                        f"{practice['teacher_score']} 分。")
        else:
            summary += (f"实训项目已推进至「{practice['stage_label']}」阶段"
                        f"（进度 {practice['progress']}%），教师尚未评分，"
                        f"按进度折算 {practice['score']} 分。")
    return {
        "mastery_score": mastery,
        "level": "优秀" if mastery >= 85 else "良好" if mastery >= 70 else "待加强" if mastery >= 50 else "基础薄弱",
        "summary": summary,
        "chapter_mastery": chapter_mastery,
        "strengths": [c["chapter"] for c in chapter_mastery if c["score"] >= 80][:3],
        "weaknesses": weaknesses[:3],
        "suggestions": (["优先复盘薄弱章节的讲义与错题，再做一遍对应章节练习。"]
                        if weaknesses else ["保持当前节奏，可挑战更高难度课程或参加认证模拟。"]),
        "source": "rule-mock",
        "data_basis": {"exams_taken": len(exam_scores),
                       "assignments_graded": len(assign_scores),
                       "chapters_done": len(done), "chapters_total": len(chapters)},
        "sources": {
            "exam": {"score": round(exam_avg) if exam_avg is not None else None,
                     "weight": w_exam, "count": len(exam_scores)},
            "assignment": {"score": round(assign_avg) if assign_avg is not None else None,
                           "weight": w_assign, "count": len(assign_scores)},
            "chapters": {"score": round(completion_rate), "weight": w_chapter,
                         "done": len(done), "total": len(chapters)},
            "practice": practice,
        },
    }


@router.post("/courses/{course_id}/assessment", response_model=dict)
def generate_assessment(course_id: int, user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)):
    """生成/重新生成课程知识评估：须学完全部章节（学生本人）；
    大模型可用时用其评估，否则规则评估，均如实标注 source。"""
    if user.role != "student":
        raise HTTPException(status_code=403, detail="只有学生可以生成自己的课程评估")
    course = get_course_or_404(db, course_id)
    check_course_visible(db, user, course_id)
    chapters = db.query(CourseChapter).filter(CourseChapter.course_id == course_id).all()
    done = db.query(ChapterCompletion).filter(
        ChapterCompletion.user_id == user.id,
        ChapterCompletion.course_id == course_id).count()
    if not chapters or done < len(chapters):
        raise HTTPException(status_code=400,
                            detail=f"尚未学完全部章节（{done}/{len(chapters)}），完成后再来评估")
    rule = _assessment_rule(db, user, course)
    result = rule
    basis = rule["data_basis"]
    practice = rule["sources"]["practice"]
    practice_txt = ""
    if practice:
        practice_txt = (
            f"实训：项目《{practice['project_title'] or '未命名'}》，当前阶段 "
            f"{practice['stage_label']}，进度 {practice['progress']}%，"
            f"方案已确认 {'是' if practice['design_confirmed'] else '否'}，"
            f"电路与程序已确认 {'是' if practice['impl_confirmed'] else '否'}，"
            + (f"教师评分 {practice['teacher_score']} 分，教师评语："
               f"{practice['teacher_comment'] or '无'}；"
               if practice["scored_by_teacher"]
               else "教师尚未评分，实训分按进度折算；"))
    prompt = (
        "请评估学生对一门课程的掌握情况，只输出 JSON。\n"
        f"课程：{course.title}\n章节：{[c.title for c in chapters]}\n"
        f"数据：考试参与 {basis['exams_taken']} 场、已批改作业 {basis['assignments_graded']} 份、"
        f"规则评估掌握度 {rule['mastery_score']} 分。\n"
        + (f"{practice_txt}\n" if practice_txt else "")
        + "给出 mastery_score(0-100)、level、summary、strengths、weaknesses、suggestions，"
        "内容须与数据一致，不要编造未提供的信息。")
    llm = _llm(
        prompt,
        {"mastery_score": "int", "level": "str", "summary": "str",
         "strengths": "list", "weaknesses": "list", "suggestions": "list"})
    if llm and isinstance(llm.get("mastery_score"), (int, float)):
        result = {**rule, **{k: llm[k] for k in
                              ("mastery_score", "level", "summary",
                               "strengths", "weaknesses", "suggestions")
                              if k in llm},
                  "source": "llm"}
    rec = db.query(CourseAssessment).filter(
        CourseAssessment.user_id == user.id,
        CourseAssessment.course_id == course_id).first()
    if rec:
        rec.mastery_score = int(result["mastery_score"])
        rec.source = result["source"]
        rec.result_json = json.dumps(result, ensure_ascii=False)
        rec.created_at = datetime.now()
    else:
        rec = CourseAssessment(user_id=user.id, course_id=course_id,
                               mastery_score=int(result["mastery_score"]),
                               source=result["source"],
                               result_json=json.dumps(result, ensure_ascii=False))
        db.add(rec)
    db.commit()
    return {**result, "course_id": course_id, "course_title": course.title}


@router.get("/courses/{course_id}/assessment", response_model=dict)
def get_assessment(course_id: int, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)):
    rec = db.query(CourseAssessment).filter(
        CourseAssessment.user_id == user.id,
        CourseAssessment.course_id == course_id).first()
    if not rec:
        # 未生成不是错误：返回 200 空态，避免前端预取时产生 404 噪声
        return {"generated": False, "course_id": course_id}
    out = json.loads(rec.result_json or "{}")
    out.update({"course_id": course_id, "created_at": rec.created_at})
    return out
