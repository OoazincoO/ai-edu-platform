"""种子数据：首次启动且用户表为空时写入。演示账号见 README。

本模块是 FastAPI + SQLAlchemy 后端（端口 8001，默认 SQLite）的
演示数据初始化：由 main.py 的启动钩子调用，写入 3 名讲师、3 个演示
账号（admin / teacher / student，对应系统的三种角色）、9 门课程及
其章节、6 个职位，以及该学生的一组学习/收藏/评论/订单/通知/社区帖
演示数据。AI 功能经 llm_client 调用大模型、失败时回退规则模拟，与
种子数据无关。全程只在最后 commit 一次，中途靠 flush 拿到自增主键。
"""
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from .models import (Comment, Course, CourseChapter, CourseOrder, Favorite,
                     Job, LearnRecord, Notification, QAPost, Teacher, User)
from .security import hash_password


def seed(db: Session):
    """写入全部演示种子数据（幂等：已有用户时直接返回，不重复灌数据）。

    参数：db 为 main.py 启动钩子传入的数据库会话。
    返回值：无。幂等靠开头的存在性判断实现——只要用户表已有任意一行
    就整体跳过，因此应用每次重启都会调用本函数但只在首次真正写库。
    注意这也意味着种子内容中途改了、旧库不会自动更新，需删库重建才生效。
    """
    # 幂等守卫：以用户表非空作为「已初始化」的标志，这是全函数唯一的跳过条件
    if db.query(User).first():
        return
    now = datetime.now()

    teachers = [
        Teacher(name="陈志远", title="教授", org="广东白云学院华为ICT学院",
                bio="从事机器学习与深度学习教学十余年，主持多项AI应用课题。"),
        Teacher(name="林晓梅", title="副教授", org="广东白云学院华为ICT学院",
                bio="大数据与数据分析方向，著有《数据处理实战》讲义。"),
        Teacher(name="周建国", title="高级工程师", org="华为云生态合作讲师",
                bio="云计算与云原生架构专家，HCIE 认证讲师。"),
    ]
    db.add_all(teachers)
    # flush 只把数据刷到数据库拿到自增 id（供后面课程引用讲师 id），不提交事务；全函数最后统一 commit，任一步失败可整体回滚，不留半套种子数据
    db.flush()

    # 三个演示账号的密码同样走 hash_password 哈希入库，不存明文；明文仅是演示口令，见 README
    admin = User(username="admin", password_hash=hash_password("admin123"),
                 nickname="平台管理员", role="admin", major="平台运营")
    teacher_user = User(username="teacher", password_hash=hash_password("teacher123"),
                        nickname="陈志远", role="teacher", major="计算机科学与技术")
    student = User(username="student", password_hash=hash_password("student123"),
                   nickname="小铭同学", role="student", major="计算机科学与技术")
    db.add_all([admin, teacher_user, student])
    db.flush()
    # 账号建好后回填讲师与教师账号的绑定关系：第一位讲师陈志远即 teacher 账号本人
    teachers[0].user_id = teacher_user.id

    # (标题, 类别, 体系, 方向, 等级, 免费, 价格, 讲师idx, 评分, 报名人数, 上架天数)
    course_specs = [
        ("Python编程基础", "理论", "软件工程", "编程基础", "入门", True, 0, 0, 4.8, 1520, 90),
        ("机器学习导论", "理论", "AI", "机器学习", "进阶", False, 299, 0, 4.9, 860, 60),
        ("数据库系统原理", "理论", "大数据", "数据存储", "入门", True, 0, 1, 4.6, 940, 75),
        ("深度学习实战：图像分类", "实训", "AI", "深度学习", "高级", False, 499, 0, 4.9, 520, 45),
        ("Spark大数据处理实训", "实训", "大数据", "数据处理", "进阶", False, 399, 1, 4.7, 430, 40),
        ("Kubernetes云原生部署实训", "实训", "云计算", "云原生", "进阶", True, 0, 2, 4.7, 610, 35),
        ("华为云HCIA认证备考", "认证", "云计算", "云服务", "入门", False, 199, 2, 4.5, 780, 50),
        ("AI工程师认证冲刺", "认证", "AI", "机器学习", "高级", False, 599, 0, 4.8, 350, 25),
        ("大数据分析师认证", "认证", "大数据", "数据分析", "进阶", True, 0, 1, 4.6, 690, 30),
    ]
    courses = []
    # 按规格表逐门建课程：created_at 用 now 减去 days 天错开上架时间，让列表按时间排序时看起来像真实运营数据而非同一时刻批量导入
    for cidx, (title, cat, system, direction, level, free, price, tidx, rating, learners, days) in enumerate(course_specs):
        c = Course(title=title, category=cat, tech_system=system, direction=direction,
                   level=level, is_free=free, price=price,
                   intro=f"{title}：系统讲解核心概念并配有配套练习，适合{level}阶段学习者。",
                   teacher_id=teachers[tidx].id, rating=rating,
                   learner_count=learners, status=1,
                   created_at=now - timedelta(days=days))
        db.add(c)
        # 每建一门课立即 flush 拿到课程 id，才能紧接着给它挂章节
        db.flush()
        # 每门课统一生成三章演示章节，时长按章递增，仅作目录展示用
        for i, ch_title in enumerate(
                [f"第一章 {title}概述", f"第二章 {title}核心知识", f"第三章 {title}综合练习"], 1):
            # 第一门课的第一章预置一个公开示例视频，让章节视频位开箱即可演示；
            # 其余章节 video_url 留空，详情页显示视频占位，讲师可在后台补填
            demo_video = ("https://www.w3schools.com/html/mov_bbb.mp4"
                          if cidx == 0 and i == 1 else None)
            db.add(CourseChapter(course_id=c.id, title=ch_title, sort=i,
                                 duration_minutes=30 + i * 15,
                                 video_url=demo_video))
        courses.append(c)

    job_specs = [
        ("Python后端开发实习生", "广州云启科技有限公司", "后端开发", "广州", "200-300元/天"),
        ("AI算法实习生", "深圳智言科技有限公司", "AI算法", "深圳", "300-400元/天"),
        ("数据分析实习生", "广州明数数据有限公司", "数据分析", "广州", "180-250元/天"),
        ("云计算运维实习生", "深圳鹏云信息技术有限公司", "云计算", "深圳", "200-280元/天"),
        ("前端开发实习生", "广州星野互动科技有限公司", "前端开发", "广州", "180-260元/天"),
        ("测试开发实习生", "佛山精测软件有限公司", "测试开发", "佛山", "170-240元/天"),
    ]
    for title, company, cat, city, salary in job_specs:
        db.add(Job(title=title, company_name=company,
                   company_intro=f"{company}是一家专注于信息技术服务的成长型企业。",
                   category=cat, city=city, salary=salary,
                   duties="参与项目开发与维护；编写技术文档；配合团队完成迭代任务。",
                   requirements="计算机相关专业在读；熟悉Python基础；有课程项目经验优先。",
                   status=1, created_by=teacher_user.id,  # 种子职位归 teacher 账号发布（审计#20 归属）
                   created_at=now - timedelta(days=7)))

    # 演示学习数据：学生已在学 Python 基础（进度60%）、收藏机器学习导论、一条通知、一条社区帖
    db.add(LearnRecord(user_id=student.id, course_id=courses[0].id,
                       progress=60, study_minutes=180, status="学习中"))
    db.add(Favorite(user_id=student.id, target_type="course",
                    target_id=courses[1].id))
    db.add(Comment(user_id=student.id, course_id=courses[1].id, rating=5,
                   content="讲解清晰，案例贴合实际，推荐！"))
    paid = CourseOrder(order_no="EDU202601010001", user_id=student.id,
                       course_id=courses[1].id, amount=courses[1].price,
                       status="已支付", created_at=now - timedelta(days=3),
                       paid_at=now - timedelta(days=3))
    db.add(paid)
    db.add(LearnRecord(user_id=student.id, course_id=courses[1].id,
                       progress=20, study_minutes=45, status="学习中"))
    db.add(Notification(user_id=student.id, type="系统",
                        title="欢迎来到智慧教育平台",
                        content="你收藏的《机器学习导论》已开始学习，继续加油。"))
    db.add(QAPost(user_id=student.id, course_id=courses[0].id,
                  title="列表和元组到底有什么区别？",
                  content="学到数据容器这一节，不太分得清列表和元组的使用场景，求讲解。"))
    # 全函数唯一的提交点：前面所有 add/flush 都在同一事务里，到这里才真正落库
    db.commit()
