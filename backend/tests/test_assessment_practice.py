"""课程知识评估纳入实训来源测试：四来源加权（考试 0.40 / 作业 0.25 /
章节 0.15 / 实训 0.20）、实训分取值（教师评分优先、否则按进度折算）、
无实训记录时与旧三来源公式完全一致。AI 走无 Key 规则降级路径。"""
import pytest

from app.database import SessionLocal
from app.models import (Assignment, AssignmentSubmission, ChapterCompletion,
                        Course, CourseChapter, Exam, ExamAttempt, ExamQuestion,
                        LearnRecord, PracticeProject, PracticeRecord, Teacher,
                        User)
from tests.conftest import auth

EXAM_SCORE = 84    # 考试得分（满分 100）
ASSIGN_SCORE = 90  # 作业得分（满分 100）


@pytest.fixture()
def actx():
    """评估专用实训课（2 章）+ 任课教师信息，与其它测试的课程隔离。"""
    db = SessionLocal()
    tuser = db.query(User).filter(User.username == "teacher").first()
    profile = db.query(Teacher).filter(Teacher.user_id == tuser.id).first()
    course = db.query(Course).filter(Course.title == "评估实训课").first()
    if not course:
        course = Course(title="评估实训课", category="实训", tech_system="软件工程",
                        direction="编程基础", level="进阶", kind="practice",
                        enroll_mode="open", is_free=True, price=0,
                        teacher_id=profile.id, status=1)
        db.add(course)
        db.commit()
        db.refresh(course)
    chapters = (db.query(CourseChapter).filter(CourseChapter.course_id == course.id)
                .order_by(CourseChapter.sort).all())
    for i in range(len(chapters), 2):
        db.add(CourseChapter(course_id=course.id, title=f"评估章节{i + 1}",
                             sort=i + 1))
    db.commit()
    chapters = (db.query(CourseChapter).filter(CourseChapter.course_id == course.id)
                .order_by(CourseChapter.sort).all())
    data = {"course_id": course.id, "teacher_user_id": tuser.id,
            "chapter_ids": [c.id for c in chapters]}
    db.close()
    return data


def _setup_student(actx, uid, practice: dict | None):
    """给学生铺齐评估数据：参加课程、学完 2 章、考试 84、作业 90，
    practice 非 None 时按其字段建一条 PracticeRecord。"""
    db = SessionLocal()
    cid = actx["course_id"]
    db.add(LearnRecord(user_id=uid, course_id=cid))
    for chid in actx["chapter_ids"]:
        db.add(ChapterCompletion(user_id=uid, course_id=cid, chapter_id=chid))
    exam = Exam(course_id=cid, created_by=actx["teacher_user_id"],
                title="评估考试", status=1)
    db.add(exam)
    db.flush()
    db.add(ExamQuestion(exam_id=exam.id, qtype="single", content="评估题",
                        options='["a", "b"]', answer="[0]", score=100, sort=1))
    db.add(ExamAttempt(exam_id=exam.id, user_id=uid, answers="{}", score=EXAM_SCORE))
    assign = Assignment(course_id=cid, created_by=actx["teacher_user_id"],
                        title="评估作业", total_score=100, status=1)
    db.add(assign)
    db.flush()
    db.add(AssignmentSubmission(assignment_id=assign.id, user_id=uid,
                                content="作业正文", status="已批改",
                                score=ASSIGN_SCORE))
    if practice is not None:
        db.add(PracticeRecord(student_id=uid, course_id=cid, **practice))
    db.commit()
    db.close()


def _gen(client, token, cid):
    r = client.post(f"/api/teaching/courses/{cid}/assessment", headers=auth(token))
    assert r.status_code == 200, r.text
    return r.json()


def test_practice_progress_counts_when_no_teacher_score(client, new_student, actx):
    token, uid, _ = new_student
    _setup_student(actx, uid, practice={
        "stage": "implement", "design_text": "方案正文",
        "circuit_netlist_url": "/uploads/practice/net.net"})
    body = _gen(client, token, actx["course_id"])
    assert body["source"] == "rule-mock"
    # 实现阶段且网表已交 → 进度 60 → 实训分 60（教师未评分）
    prac = body["sources"]["practice"]
    assert prac["score"] == 60 and prac["progress"] == 60
    assert prac["stage"] == "implement" and prac["finished"] is False
    assert prac["teacher_score"] is None and prac["scored_by_teacher"] is False
    assert prac["weight"] == 0.2
    assert body["sources"]["exam"] == {"score": EXAM_SCORE, "weight": 0.4, "count": 1}
    assert body["sources"]["assignment"]["score"] == ASSIGN_SCORE
    assert body["sources"]["assignment"]["weight"] == 0.25
    assert body["sources"]["chapters"] == {"score": 100, "weight": 0.15,
                                           "done": 2, "total": 2}
    expected = round((EXAM_SCORE * 0.40 + ASSIGN_SCORE * 0.25 + 100 * 0.15
                      + 60 * 0.20) / (0.40 + 0.25 + 0.15 + 0.20))
    assert body["mastery_score"] == expected == 83
    assert "实训" in body["summary"] and "60" in body["summary"]
    # GET 已生成评估：实训明细仍在返回结构里
    r = client.get(f"/api/teaching/courses/{actx['course_id']}/assessment",
                   headers=auth(token))
    assert r.status_code == 200
    assert r.json()["sources"]["practice"]["progress"] == 60


def test_practice_teacher_score_takes_priority(client, new_student, actx):
    token, uid, _ = new_student
    db = SessionLocal()
    proj = PracticeProject(course_id=actx["course_id"], title="评估项目")
    db.add(proj)
    db.commit()
    pid = proj.id
    db.close()
    _setup_student(actx, uid, practice={
        "stage": "done", "design_text": "方案正文", "project_id": pid,
        "teacher_score": 95, "teacher_comment": "作品完成度高"})
    body = _gen(client, token, actx["course_id"])
    prac = body["sources"]["practice"]
    # 教师评分优先于进度折算（进度虽为 100 也用 95）
    assert prac["score"] == 95 and prac["teacher_score"] == 95
    assert prac["scored_by_teacher"] is True and prac["finished"] is True
    assert prac["progress"] == 100
    assert prac["teacher_comment"] == "作品完成度高"
    assert prac["project_title"] == "评估项目"
    expected = round((EXAM_SCORE * 0.40 + ASSIGN_SCORE * 0.25 + 100 * 0.15
                      + 95 * 0.20) / (0.40 + 0.25 + 0.15 + 0.20))
    assert body["mastery_score"] == expected == 90
    assert "教师评分 95 分" in body["summary"]


def test_practice_design_stage_progress(client, new_student, actx):
    token, uid, _ = new_student
    _setup_student(actx, uid, practice={
        "stage": "design", "design_text": "刚提交的方案"})
    body = _gen(client, token, actx["course_id"])
    prac = body["sources"]["practice"]
    assert prac["progress"] == 25 and prac["score"] == 25
    expected = round((EXAM_SCORE * 0.40 + ASSIGN_SCORE * 0.25 + 100 * 0.15
                      + 25 * 0.20) / (0.40 + 0.25 + 0.15 + 0.20))
    assert body["mastery_score"] == expected == 76


def test_no_practice_record_keeps_old_formula(client, new_student, actx):
    token, uid, _ = new_student
    _setup_student(actx, uid, practice=None)
    body = _gen(client, token, actx["course_id"])
    assert body["sources"]["practice"] is None
    assert body["sources"]["exam"]["weight"] == 0.5
    assert body["sources"]["assignment"]["weight"] == 0.3
    assert body["sources"]["chapters"]["weight"] == 0.2
    expected = round((EXAM_SCORE * 0.5 + ASSIGN_SCORE * 0.3 + 100 * 0.2)
                     / (0.5 + 0.3 + 0.2))
    assert body["mastery_score"] == expected == 89
    assert "实训" not in body["summary"]
