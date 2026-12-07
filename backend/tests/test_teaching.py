"""作业及考试模块测试：范围收录、作业全流程、AI 批改融合、考试判分、知识评估。"""
import pytest

from app.database import SessionLocal
from app.models import (ChapterCompletion, Course, CourseChapter, LearnRecord,
                        Teacher, User)
from tests.conftest import auth


@pytest.fixture()
def ctx():
    db = SessionLocal()
    teacher_user = db.query(User).filter(User.username == "teacher").first()
    student_user = db.query(User).filter(User.username == "student").first()
    profile = db.query(Teacher).filter(Teacher.user_id == teacher_user.id).first()
    own_course = db.query(Course).filter(Course.teacher_id == profile.id).first()
    other_course = db.query(Course).filter(Course.teacher_id != profile.id).first()
    # student 参加 teacher 名下课程
    if not db.query(LearnRecord).filter(
            LearnRecord.user_id == student_user.id,
            LearnRecord.course_id == own_course.id).first():
        db.add(LearnRecord(user_id=student_user.id, course_id=own_course.id))
        db.commit()
    data = {"own_course_id": own_course.id, "other_course_id": other_course.id,
            "student_id": student_user.id}
    db.close()
    return data


def test_assignment_scope_and_flow(client, teacher_token, student_token, ctx):
    cid = ctx["own_course_id"]
    # 教师在他人课程布置作业 → 403
    r = client.post("/api/teaching/assignments",
                    json={"course_id": ctx["other_course_id"], "title": "越权作业"},
                    headers=auth(teacher_token))
    assert r.status_code == 403
    # 教师在自己课程布置
    r = client.post("/api/teaching/assignments",
                    json={"course_id": cid, "title": "第一章练习",
                          "content": "写一个求和函数", "total_score": 100},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    aid = r.json()["id"]
    # 已参加学生可见
    r = client.get("/api/teaching/assignments", headers=auth(student_token))
    assert any(a["id"] == aid for a in r.json()["items"])
    assert r.json()["items"][0]["my_status"] in ("未提交", "待批改", "已批改")
    # 学生提交
    r = client.post(f"/api/teaching/assignments/{aid}/submit",
                    json={"content": "def add(a, b):\n    return a + b\n"},
                    headers=auth(student_token))
    assert r.status_code == 200 and r.json()["status"] == "待批改"
    sid = r.json()["id"]
    # AI 自动批改给建议（测试环境无 Key → rule-mock，如实标注）
    r = client.post(f"/api/teaching/submissions/{sid}/ai-grade",
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "rule-mock"
    assert 0 <= r.json()["suggested_score"] <= 100
    # 教师终审落分
    r = client.post(f"/api/teaching/submissions/{sid}/grade",
                    json={"score": 88, "comment": "不错"},
                    headers=auth(teacher_token))
    assert r.status_code == 200 and r.json()["status"] == "已批改"
    # 批改后学生不可再改提交
    r = client.post(f"/api/teaching/assignments/{aid}/submit",
                    json={"content": "def add(a, b):\n    return a + b\n"},
                    headers=auth(student_token))
    assert r.status_code == 400


def test_exam_flow_and_grading(client, teacher_token, student_token, ctx):
    cid = ctx["own_course_id"]
    questions = [
        {"qtype": "single", "content": "Python 中列表的定义符号是？",
         "options": ["()", "[]", "{}"], "answer": [1], "score": 10},
        {"qtype": "multiple", "content": "以下哪些是 Python 关键字？",
         "options": ["def", "func", "return", "print"], "answer": [0, 2], "score": 10},
        {"qtype": "judge", "content": "Python 中字符串不可变。",
         "options": [], "answer": [0], "score": 10},
    ]
    r = client.post("/api/teaching/exams",
                    json={"course_id": cid, "title": "第一章测验", "questions": questions},
                    headers=auth(teacher_token))
    assert r.status_code == 200, r.text
    eid = r.json()["id"]
    assert r.json()["total_score"] == 30
    # 学生详情不含答案
    r = client.get(f"/api/teaching/exams/{eid}", headers=auth(student_token))
    assert r.status_code == 200
    assert all("answer" not in q for q in r.json()["questions"])
    qids = [q["id"] for q in r.json()["questions"]]
    # 交卷：第 1、3 题对，第 2 题错 → 20 分
    answers = {str(qids[0]): [1], str(qids[1]): [0], str(qids[2]): [0]}
    r = client.post(f"/api/teaching/exams/{eid}/submit",
                    json={"answers": answers}, headers=auth(student_token))
    assert r.status_code == 200, r.text
    assert r.json()["score"] == 20
    # 重复交卷拒绝
    r = client.post(f"/api/teaching/exams/{eid}/submit",
                    json={"answers": answers}, headers=auth(student_token))
    assert r.status_code == 400
    # 复盘可见正确答案
    r = client.get(f"/api/teaching/exams/{eid}/my-result", headers=auth(student_token))
    assert r.json()["score"] == 20
    assert r.json()["detail"][0]["correct_answer"] == [1]
    # 教师成绩名单
    r = client.get(f"/api/teaching/exams/{eid}/attempts", headers=auth(teacher_token))
    assert r.json()["total"] == 1 and r.json()["items"][0]["score"] == 20


def test_exam_validation(client, teacher_token, ctx):
    r = client.post("/api/teaching/exams",
                    json={"course_id": ctx["own_course_id"], "title": "坏卷",
                          "questions": [{"qtype": "single", "content": "q",
                                         "options": ["a", "b"], "answer": [0, 1]}]},
                    headers=auth(teacher_token))
    assert r.status_code == 400


def test_assessment_requires_completion_then_generates(client, student_token, ctx):
    cid = ctx["own_course_id"]
    # 未学完 → 400
    r = client.post(f"/api/teaching/courses/{cid}/assessment", headers=auth(student_token))
    assert r.status_code == 400
    # 补齐全部章节完成记录
    db = SessionLocal()
    chapters = db.query(CourseChapter).filter(CourseChapter.course_id == cid).all()
    for ch in chapters:
        if not db.query(ChapterCompletion).filter(
                ChapterCompletion.user_id == ctx["student_id"],
                ChapterCompletion.chapter_id == ch.id).first():
            db.add(ChapterCompletion(user_id=ctx["student_id"],
                                     course_id=cid, chapter_id=ch.id))
    db.commit()
    db.close()
    r = client.post(f"/api/teaching/courses/{cid}/assessment", headers=auth(student_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert 0 <= body["mastery_score"] <= 100
    assert body["source"] == "rule-mock"
    assert body["chapter_mastery"]
    # 可读取已生成的评估
    r = client.get(f"/api/teaching/courses/{cid}/assessment", headers=auth(student_token))
    assert r.status_code == 200
