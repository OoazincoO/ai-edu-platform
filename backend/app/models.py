"""ORM 模型模块：定义教育平台的全部数据库表结构。

本文件是 FastAPI + SQLAlchemy 后端（端口 8001，默认 SQLite）的
数据层：每个类对应一张 edu_ 前缀的表，涵盖用户、讲师、课程、章节、
订单、学习记录、收藏、评论、职位、投递，以及 AI 答疑日志、AI 面试
记录、站内通知与社区问答帖。系统包含 admin / teacher / student
三种角色（存于 User.role），AI 功能经 llm_client 调用大模型、失败
时回退规则模拟，本模块只定义结构与关系，不写业务逻辑。
"""
from datetime import datetime

from sqlalchemy import (Boolean, Column, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import relationship

from .database import Base


def now():
    """统一的当前时间生成函数，供各模型的创建时间/更新时间默认值调用。

    返回值：本地当前 datetime。用函数而非 datetime.now() 直接量作默认值，
    是为了让每行在插入时才取当时时间，而不是模块加载时固定一个值。
    """
    return datetime.now()


class User(Base):
    """用户表：平台所有登录账号，学生、教师、管理员共用一张表靠 role 区分。

    权限校验（security.require_roles）与数据范围过滤都依据 role 字段；
    status 为 1 表示启用、非 1 表示禁用，禁用账号即使令牌未过期也会被
    get_current_user 拒绝。
    """
    __tablename__ = "edu_user"
    id = Column(Integer, primary_key=True)  # 主键，用户唯一 id，JWT 的 sub 即此值
    username = Column(String(50), unique=True, nullable=False, index=True)  # 登录名，全局唯一并建索引加速登录查询
    password_hash = Column(String(255), nullable=False)  # 密码哈希（PBKDF2，见 security.hash_password），绝不存明文
    nickname = Column(String(50))  # 昵称/展示名
    avatar_url = Column(String(255))  # 头像图片地址
    major = Column(String(100))  # 专业
    role = Column(String(20), nullable=False, default="student")  # student/teacher/admin
    phone = Column(String(30))  # 手机号
    email = Column(String(100))  # 邮箱
    status = Column(Integer, default=1)  # 账号状态：1 启用 / 0 禁用
    token_version = Column(Integer, default=0, nullable=False)  # 令牌版本号：改密/重置时 +1，旧 JWT 立即失效（审计#1）
    # 教师身份申请（注册默认 student，教师身份走申请+管理员审核，不开放自助提权）：
    # none 未申请 / pending 待审核 / approved 已通过 / rejected 已拒绝（拒绝后可再次申请）
    role_apply_status = Column(String(20), nullable=False, default="none")
    role_apply_reason = Column(Text)  # 申请理由（申请人填写）
    role_apply_at = Column(DateTime)  # 最近一次申请时间
    created_at = Column(DateTime, default=now)  # 注册时间


class Teacher(Base):
    """讲师表：课程讲师的展示资料，与登录账号 User 分开存放。

    一名讲师可以没有登录账号（user_id 可空，如外部合作讲师），也可以
    绑定一个 role=teacher 的账号；课程通过 teacher_id 挂到讲师名下。
    """
    __tablename__ = "edu_teacher"
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=True)  # 关联登录账号，可空
    name = Column(String(50), nullable=False)  # 讲师姓名（展示用）
    title = Column(String(50))  # 职称
    org = Column(String(100))  # 所属院校/机构
    bio = Column(Text)  # 个人简介
    avatar_url = Column(String(255))  # 头像图片地址
    courses = relationship("Course", back_populates="teacher")  # 该讲师开设的全部课程（反向关系）


class Course(Base):
    """课程表：平台课程的主表，含分类、定价、讲师与上下架状态。

    category/tech_system/direction/level 是课程发现与 AI 学习路径推荐
    的筛选维度；status 控制上下架，下架课程不应再出现在学生端列表中。
    chapters 关系带级联删除：删课程时其章节一并删除，避免孤儿数据。
    """
    __tablename__ = "edu_course"
    id = Column(Integer, primary_key=True)  # 主键
    title = Column(String(150), nullable=False)  # 课程标题
    category = Column(String(20), nullable=False)  # 理论/实训/认证
    tech_system = Column(String(50))  # 技术体系: AI/大数据/云计算/软件工程...
    direction = Column(String(50))  # 技术方向: 机器学习/云原生...
    level = Column(String(20), default="入门")  # 入门/进阶/高级
    is_free = Column(Boolean, default=True)  # 是否免费课程
    price = Column(Float, default=0)  # 价格（元），免费课程为 0
    kind = Column(String(20), nullable=False, default="normal")  # 课程类型：normal 普通课程 / practice 实训课（四阶段项目制流程）
    # 报名方式：open 不收费（免费开放）/ paid 收费 / redeem 课程兑换（凭兑换码报名）；
    # 与 is_free/price 由接口层保持一致：open→is_free=True,price=0；paid→is_free=False,price>0；redeem→is_free=False,price=0
    enroll_mode = Column(String(20), nullable=False, default="open")
    cover_url = Column(String(255))  # 封面图片地址
    intro = Column(Text)  # 课程简介
    teacher_id = Column(Integer, ForeignKey("edu_teacher.id"), nullable=False)  # 授课讲师，必填
    learner_count = Column(Integer, default=0)  # 累计学习人数（冗余计数，避免每次聚合统计）
    rating = Column(Float, default=0)  # 综合评分（评论均分冗余维护）
    status = Column(Integer, default=1)  # 1 上架 / 0 下架
    created_at = Column(DateTime, default=now)  # 上架时间
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最近编辑时间：编辑课程/章节时自动刷新，供「收藏课程更新」提醒判定（审计#25）
    teacher = relationship("Teacher", back_populates="courses")  # 授课讲师对象
    chapters = relationship("CourseChapter", back_populates="course",
                            cascade="all, delete-orphan", order_by="CourseChapter.sort")  # 章节列表，始终按 sort 排序返回


class CourseChapter(Base):
    """课程章节表：一门课程的目录条目，按 sort 决定先后顺序。"""
    __tablename__ = "edu_course_chapter"
    id = Column(Integer, primary_key=True)  # 主键，学习记录的 last_chapter_id 指向它
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False)  # 所属课程
    title = Column(String(150), nullable=False)  # 章节标题
    sort = Column(Integer, default=1)  # 排序序号，越小越靠前
    duration_minutes = Column(Integer, default=0)  # 预计学习时长（分钟）
    video_url = Column(String(500))  # 章节视频地址，可空（空时详情页显示视频占位）
    doc_url = Column(String(500))  # 章节文档地址，可空
    course = relationship("Course", back_populates="chapters")  # 所属课程对象


class ChapterCompletion(Base):
    """章节完成记录表：学生学完一章落一条，学习进度由完成数/总章数折算（审计#6）。

    唯一约束保证同一学生对同一章节只有一条完成记录，重复点「学完本章」
    幂等。此前进度靠学生自填滑杆（可直填 100%、可倒退、时长可填负数），
    学习报告/路径/薄弱点的数据源头不可信；改为完成事件驱动后，进度、
    状态与累计时长（按章节时长累加）都由服务端按事实计算。
    """
    __tablename__ = "edu_chapter_completion"
    __table_args__ = (UniqueConstraint("user_id", "course_id", "chapter_id",
                                       name="uq_completion_user_chapter"),)
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 学生
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False)  # 课程
    chapter_id = Column(Integer, ForeignKey("edu_course_chapter.id"), nullable=False)  # 章节
    created_at = Column(DateTime, default=now)  # 完成时间


class CourseOrder(Base):
    """课程订单表：学生购买付费课程的订单记录。

    本项目为课程演示，支付状态由业务接口流转（待支付→已支付等），
    paid_at 记录实际支付时间，未支付时为空。
    """
    __tablename__ = "edu_course_order"
    id = Column(Integer, primary_key=True)  # 主键
    order_no = Column(String(40), unique=True, nullable=False)  # 业务订单号，全局唯一，供展示与对账
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 下单学生
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False)  # 购买的课程
    amount = Column(Float, default=0)  # 订单金额（元），下单时按课程价格快照写入
    status = Column(String(20), default="待支付")  # 待支付/已支付/已取消/已退款
    created_at = Column(DateTime, default=now)  # 下单时间
    paid_at = Column(DateTime, nullable=True)  # 支付完成时间，未支付为空
    course = relationship("Course")  # 所购课程对象


class LearnRecord(Base):
    """学习记录表：一个学生在一门课程上的进度，一人一课只允许一条。

    唯一约束 uq_learn_user_course 保证同一学生对同一课程只有一条记录，
    再次学习时更新该记录的进度而非新建，这是进度接口幂等更新的依据。
    """
    __tablename__ = "edu_learn_record"
    __table_args__ = (UniqueConstraint("user_id", "course_id", name="uq_learn_user_course"),)
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 学习的学生
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False)  # 学习的课程
    last_chapter_id = Column(Integer, ForeignKey("edu_course_chapter.id"), nullable=True)  # 上次学到的章节，用于续学定位，未开始时为空
    progress = Column(Float, default=0)  # 0-100
    study_minutes = Column(Integer, default=0)  # 累计学习时长（分钟）
    status = Column(String(20), default="学习中")  # 学习中/已完成
    created_at = Column(DateTime, default=now)  # 首次开始学习时间
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最近更新时间，每次 update 自动刷新
    course = relationship("Course")  # 对应课程对象


class Favorite(Base):
    """收藏：课程/职位多态。

    同一用户对同一对象只能收藏一次：唯一约束 uq_fav_user_target
    从数据库层防重复收藏，重复提交会触发完整性错误而非产生两条记录。
    """
    __tablename__ = "edu_favorite"
    __table_args__ = (UniqueConstraint("user_id", "target_type", "target_id",
                                       name="uq_fav_user_target"),)
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 收藏的学生
    target_type = Column(String(20), nullable=False)  # course/job
    target_id = Column(Integer, nullable=False)  # 被收藏对象的主键；因是多态关联，不设外键，靠 target_type 区分去哪张表查
    created_at = Column(DateTime, default=now)  # 收藏时间


class Comment(Base):
    """课程评论表：学生对课程的评分与文字评价，评分会汇总到 Course.rating。"""
    __tablename__ = "edu_comment"
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 评论的学生
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False)  # 被评论的课程
    rating = Column(Integer, default=5)  # 1-5
    content = Column(Text, nullable=False)  # 评论正文
    created_at = Column(DateTime, default=now)  # 评论时间
    user = relationship("User")  # 评论者对象，用于展示昵称


class Job(Base):
    """公司信息并入职位字段（company_name / company_intro）。

    职位表：就业模块的招聘职位，本项目不单设公司表，公司名称与简介
    直接冗余在职位行上。status 控制上下架，AI 面试可按职位方向出题。
    """
    __tablename__ = "edu_job"
    id = Column(Integer, primary_key=True)  # 主键
    title = Column(String(150), nullable=False)  # 职位名称
    company_name = Column(String(150), nullable=False)  # 招聘公司名称
    company_intro = Column(Text)  # 公司简介
    category = Column(String(50))  # 职位分类: 后端开发/AI算法/数据/云计算/前端/测试...
    city = Column(String(50))  # 工作城市
    salary = Column(String(50))  # 薪资描述（字符串，如「200-300元/天」，不做数值计算）
    duties = Column(Text)  # 岗位职责
    requirements = Column(Text)  # 任职要求
    status = Column(Integer, default=1)  # 1 上架 / 0 下架
    created_by = Column(Integer, ForeignKey("edu_user.id"), nullable=True)  # 发布者账号：教师归属校验依据（审计#20），历史数据可空（仅 admin 可改）
    source = Column(String(20), default="local")  # 数据来源: local 本地发布 / remotive 实时同步
    external_id = Column(String(64), nullable=True)  # 外部岗位唯一标识（remotive-<id>），同步去重用，本地岗位为空
    external_url = Column(String(500), nullable=True)  # 外部岗位原文链接，实时岗位投递走原文
    synced_at = Column(DateTime, nullable=True)  # 最近一次同步时间，本地岗位为空
    created_at = Column(DateTime, default=now)  # 发布时间


class JobApplication(Base):
    """职位投递表：学生对某个职位的投递与审核状态。

    唯一约束 uq_apply_user_job 保证同一学生对同一职位只能投递一次，
    防止重复投递；审核结果写入 status 与 review_remark。
    """
    __tablename__ = "edu_job_application"
    __table_args__ = (UniqueConstraint("user_id", "job_id", name="uq_apply_user_job"),)
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 投递的学生
    job_id = Column(Integer, ForeignKey("edu_job.id"), nullable=False)  # 投递的职位
    resume_text = Column(Text)  # 简历文本
    resume_url = Column(String(255))  # 简历文件 URL
    status = Column(String(20), default="待审核")  # 待审核/待定/通过/拒绝
    review_remark = Column(String(255))  # 审核备注（审核人填写）
    created_at = Column(DateTime, default=now)  # 投递时间
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最近更新时间（审核时自动刷新）
    job = relationship("Job")  # 所投职位对象
    user = relationship("User")  # 投递学生对象


class AIChatLog(Base):
    """AI 答疑多轮对话日志（阶段 C 使用，本轮先建表）。"""
    __tablename__ = "edu_ai_chat_log"
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 提问的学生
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=True)  # 提问所关联的课程，可空（通用答疑时为空）
    session_id = Column(String(64), index=True)  # 会话 id：同一轮多轮对话共享此值并建索引，按它聚合还原上下文
    role = Column(String(20), nullable=False)  # user/assistant
    content = Column(Text, nullable=False)  # 本条消息正文（问题或 AI 回答）
    created_at = Column(DateTime, default=now)  # 消息时间，按它排序还原对话顺序


class GradeRecord(Base):
    """AI 作业批改记录表（审计#13）：每次批改落库，刷新不丢、可回看。

    此前批改是纯计算不落库：结果只在页面内存、刷新即丢，也不关联课程、
    教师无从查看。现在每次批改存题目/代码/总分/来源与完整结果 JSON，
    学生可看自己的历史，教师可按自己名下课程查看学生的批改情况。
    """
    __tablename__ = "edu_grade_record"
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 提交批改的学生
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=True)  # 可选关联课程
    problem = Column(Text)  # 题目描述
    code = Column(Text)  # 提交的代码
    language = Column(String(30), default="Python")  # 编程语言
    total = Column(Integer, default=0)  # 批改总分
    source = Column(String(20), default="rule-mock")  # llm / rule-mock
    result_json = Column(Text)  # 完整批改结果 JSON（维度分/问题/建议/参考代码）
    created_at = Column(DateTime, default=now)  # 批改时间
    user = relationship("User")  # 提交学生
    course = relationship("Course")  # 关联课程


class InterviewRecord(Base):
    """数字人 AI 面试记录（阶段 D 使用，本轮先建表）。"""
    __tablename__ = "edu_interview_record"
    id = Column(Integer, primary_key=True)  # 主键；其字符串形式同时被 schemas 用作面试 session_id
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 参加面试的学生
    job_id = Column(Integer, ForeignKey("edu_job.id"), nullable=True)  # 关联职位（按方向出题时为空）
    status = Column(String(20), default="进行中")  # 进行中/已完成
    score = Column(Float, nullable=True)  # 面试总分，面试完成评分后才有值
    report_text = Column(Text)  # AI 生成的面试评价报告文本
    qa_json = Column(Text)  # 问答过程 JSON 字符串
    created_at = Column(DateTime, default=now)  # 面试开始时间


class Notification(Base):
    """站内通知（阶段 E 学习提醒使用，本轮先建表）。"""
    __tablename__ = "edu_notification"
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 接收通知的用户（通知按用户隔离，只能看自己的）
    type = Column(String(30), default="系统")  # 系统/课程更新/计划到期/就业
    title = Column(String(150), nullable=False)  # 通知标题
    content = Column(Text)  # 通知正文
    is_read = Column(Boolean, default=False)  # 是否已读，未读计数按它统计
    broadcast_id = Column(Integer, ForeignKey("edu_course_broadcast.id"), nullable=True)  # 课程广播来源（广播通知才有值，广播已读数按它统计）
    related_type = Column(String(30), nullable=True)  # 关联对象类型：course/job（点击通知跳转用，审计#25）
    related_id = Column(Integer, nullable=True)  # 关联对象 id
    created_at = Column(DateTime, default=now)  # 通知生成时间


class PostLike(Base):
    """社区点赞表（审计#24）：一个用户对一个帖子/回复只能点一次（唯一约束），再点取消。"""
    __tablename__ = "edu_post_like"
    __table_args__ = (UniqueConstraint("user_id", "post_id", name="uq_like_user_post"),)
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 点赞用户
    post_id = Column(Integer, ForeignKey("edu_qa_post.id"), nullable=False)  # 被点赞的帖子/回复
    created_at = Column(DateTime, default=now)  # 点赞时间


class QAPost(Base):
    """学习社区问答帖（阶段 E 使用，本轮先建表；parent_id 自引用表示回复）。"""
    __tablename__ = "edu_qa_post"
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 发帖/回复的用户
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=True)  # 关联课程，可空（与课程无关的帖子）
    parent_id = Column(Integer, ForeignKey("edu_qa_post.id"), nullable=True)  # 父帖 id：为空表示主帖，非空表示对该帖的回复（自引用实现一层回复结构）
    title = Column(String(150))  # 帖子标题，回复通常为空
    content = Column(Text, nullable=False)  # 帖子/回复正文
    created_at = Column(DateTime, default=now)  # 发帖时间
    user = relationship("User")  # 发帖人对象，用于展示昵称
    course = relationship("Course")  # 关联课程对象，用于展示课程名


class CodeSnippet(Base):
    """AI 编程工坊的代码片段：学生在工坊里写的代码按账号保存，随时载入继续改。
    只属于本人，他人不可见（接口层按 user_id 隔离，越权统一 404）。"""
    __tablename__ = "edu_code_snippet"
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False, index=True)  # 片段所有者
    title = Column(String(100), nullable=False)  # 片段标题（保存时学生自取）
    language = Column(String(20), nullable=False, default="Python")  # 编程语言
    code = Column(Text, nullable=False)  # 代码正文
    created_at = Column(DateTime, default=now)  # 创建时间
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最近修改时间


class CourseTopology(Base):
    """课程知识拓扑缓存：拓扑图由课程内容（章节标题 + 讲义要点）生成，
    内容哈希不变时直接复用缓存，老师改了章节或讲义才重新生成。"""
    __tablename__ = "edu_course_topology"
    id = Column(Integer, primary_key=True)  # 主键
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False, unique=True)  # 所属课程（一课一份拓扑）
    content_hash = Column(String(64), nullable=False)  # 生成时所依据内容的 SHA256，判定缓存是否过期
    graph_json = Column(Text)  # 拓扑图 JSON：{nodes:[{id,label,chapter_id,chapter_sort}], edges:[{from,to}]}
    source = Column(String(20), default="rule-mock")  # 生成来源：llm 真实大模型 / rule-mock 规则降级
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最近一次生成时间


class Assignment(Base):
    """课程作业（作业及考试模块）：教师在自己名下课程内布置，学生提交、
    教师打分。deadline 之后提交标记 is_late，批改后锁定不可再改。"""
    __tablename__ = "edu_assignment"
    id = Column(Integer, primary_key=True)  # 主键
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False, index=True)  # 所属课程
    created_by = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 布置教师账号
    title = Column(String(150), nullable=False)  # 作业标题
    content = Column(Text)  # 作业要求说明
    deadline = Column(DateTime, nullable=True)  # 截止时间，可空（不限期）
    total_score = Column(Integer, default=100)  # 满分
    grading_mode = Column(String(20), default="manual")  # 批改方式：ai AI 自动批改（提交即落分）/ manual 教师手动批改
    status = Column(Integer, default=1)  # 1 发布 / 0 草稿（学生不可见）
    created_at = Column(DateTime, default=now)  # 发布时间


class AssignmentSubmission(Base):
    """作业提交：同一学生对同一作业只有一条，批改前可覆盖重交。"""
    __tablename__ = "edu_assignment_submission"
    __table_args__ = (UniqueConstraint("assignment_id", "user_id", name="uq_submit_assignment_user"),)
    id = Column(Integer, primary_key=True)  # 主键
    assignment_id = Column(Integer, ForeignKey("edu_assignment.id"), nullable=False, index=True)  # 所属作业
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 提交学生
    content = Column(Text)  # 提交正文
    attachment_url = Column(String(500), nullable=True)  # 附件地址，可空
    is_late = Column(Boolean, default=False)  # 是否迟交（提交时按 deadline 判定）
    status = Column(String(20), default="待批改")  # 待批改/已批改
    score = Column(Integer, nullable=True)  # 得分（批改后）
    comment = Column(Text, nullable=True)  # 教师评语
    submitted_at = Column(DateTime, default=now)  # 最近提交时间
    graded_at = Column(DateTime, nullable=True)  # 批改时间


class Exam(Base):
    """课程考试/测验（作业及考试模块）：教师组卷，客观题自动判分。
    status=1 发布后学生可见；题目答案只对教师与交卷后的学生（复盘）下发。"""
    __tablename__ = "edu_exam"
    id = Column(Integer, primary_key=True)  # 主键
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False, index=True)  # 所属课程
    created_by = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 出题教师账号
    title = Column(String(150), nullable=False)  # 考试标题
    description = Column(Text)  # 考试说明
    duration_minutes = Column(Integer, default=0)  # 建议时长（分钟，0 不限；前端计时提示用）
    deadline = Column(DateTime, nullable=True)  # 截止时间，可空（不限期）；截止后学生不可进入作答/交卷，复盘不受影响
    status = Column(Integer, default=1)  # 1 发布 / 0 草稿
    created_at = Column(DateTime, default=now)  # 创建时间
    questions = relationship("ExamQuestion", back_populates="exam",
                             cascade="all, delete-orphan", order_by="ExamQuestion.sort")


class ExamQuestion(Base):
    """考试题目：题型 single 单选 / multiple 多选 / judge 判断；
    options 为选项文本 JSON 数组，answer 为正确选项下标 JSON 数组
    （判断题 options 固定为 [正确, 错误]）。客观题按集合全等判分。"""
    __tablename__ = "edu_exam_question"
    id = Column(Integer, primary_key=True)  # 主键
    exam_id = Column(Integer, ForeignKey("edu_exam.id"), nullable=False, index=True)  # 所属考试
    qtype = Column(String(20), nullable=False, default="single")  # 题型
    content = Column(Text, nullable=False)  # 题干
    options = Column(Text)  # 选项 JSON 数组
    answer = Column(Text)  # 正确下标 JSON 数组
    score = Column(Integer, default=5)  # 本题分值
    sort = Column(Integer, default=1)  # 题序
    exam = relationship("Exam", back_populates="questions")


class ExamAttempt(Base):
    """考试作答记录：一名学生对一场考试只有一次正式作答（交卷即判分）。"""
    __tablename__ = "edu_exam_attempt"
    __table_args__ = (UniqueConstraint("exam_id", "user_id", name="uq_attempt_exam_user"),)
    id = Column(Integer, primary_key=True)  # 主键
    exam_id = Column(Integer, ForeignKey("edu_exam.id"), nullable=False, index=True)  # 所属考试
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 作答学生
    answers = Column(Text)  # 作答 JSON：{question_id: [下标...]}
    score = Column(Integer, default=0)  # 总得分（自动判分）
    submitted_at = Column(DateTime, default=now)  # 交卷时间


class PracticeProject(Base):
    """实训项目（实训课模块）：任课老师在自己名下实训课内预置的项目选项，
    学生只能从中选一个进入四阶段流程，不能自创（用户拍板决策 1）。"""
    __tablename__ = "edu_practice_project"
    id = Column(Integer, primary_key=True)  # 主键
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False, index=True)  # 所属实训课
    title = Column(String(200), nullable=False)  # 项目名称（可含等级后缀）
    level = Column(String(10))  # 难度等级：A级/B级/C级
    source_type = Column(String(50))  # 项目来源类型：工程/产业、社会问题、科研任务、其他等
    year = Column(Integer)  # 引入/更新年份
    description = Column(Text)  # 拟解决的核心复杂问题（项目说明）
    deliverables = Column(String(255))  # 学生产出成果形式（设计方案、硬件电路图、程序、报告、作品等）
    sort = Column(Integer, default=1)  # 展示排序
    created_at = Column(DateTime, default=now)  # 创建时间


class PracticeRecord(Base):
    """学生实训记录（实训课模块）：一名学生在一门实训课只有一条，承载四阶段状态机。

    stage 流转：design（设计方案）→ implement（电路与程序）→ final（提交作品）
    → done（已完成）。AI 检测只给增修意见、永不拦截（决策 2）：每阶段由学生
    本人点「确认无误」才推进 stage，确认时间落 design_confirmed_at /
    impl_confirmed_at；全部提交与每次 AI 评审都追加进 history 留痕。
    学习进度按阶段折算写回 LearnRecord.progress（决策 3）。
    """
    __tablename__ = "edu_practice_record"
    __table_args__ = (UniqueConstraint("student_id", "course_id",
                                       name="uq_practice_student_course"),)
    id = Column(Integer, primary_key=True)  # 主键
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False, index=True)  # 所属实训课
    student_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False, index=True)  # 学生账号
    project_id = Column(Integer, ForeignKey("edu_practice_project.id"), nullable=True)  # 选定的项目
    stage = Column(String(20), nullable=False, default="design")  # design/implement/final/done
    design_text = Column(Text)  # 设计方案正文
    design_file_url = Column(String(500))  # 设计方案文件地址（可选，.md/.pdf/.doc/.docx，与文本并存：文本作正文/摘要、文件作成果存档）
    design_feedback = Column(Text)  # 最近一次方案 AI 检测意见（JSON 文本）
    design_source = Column(String(20))  # 方案检测来源：llm / rule-mock
    design_confirmed_at = Column(DateTime, nullable=True)  # 学生确认方案无误的时间
    circuit_preview_url = Column(String(500))  # 电路三件套①：预览图（png/jpg/pdf）
    circuit_source_url = Column(String(500))  # 电路三件套②：EDA 源文件
    circuit_netlist_url = Column(String(500))  # 电路三件套③：网表文件（AI 解析检测的对象）
    circuit_desc = Column(Text)  # 电路说明文字
    code_text = Column(Text)  # 软件程序（C 语言）正文（旧提交形式，保留兼容回显）
    code_archive_url = Column(String(500))  # 软件程序压缩包地址（现行提交形式：源码工程打包 .zip/.rar/.7z/.tar.gz）
    impl_feedback = Column(Text)  # 最近一次实现阶段检测意见（JSON 文本）
    impl_source = Column(String(20))  # 实现检测来源：llm / rule-mock
    impl_confirmed_at = Column(DateTime, nullable=True)  # 学生确认实现无误的时间
    final_files = Column(Text)  # 作品文件 URL 列表（JSON 文本）
    final_note = Column(Text)  # 作品说明
    teacher_score = Column(Integer, nullable=True)  # 教师对最终作品的评分（0-100），评分后才有值
    teacher_comment = Column(Text)  # 教师评语
    history = Column(Text)  # 全程留痕（JSON 数组文本）：每次提交/评审/确认/评分追加一条
    created_at = Column(DateTime, default=now)  # 选项目（建记录）时间
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最近更新时间
    project = relationship("PracticeProject")  # 选定项目对象
    student = relationship("User")  # 学生对象


class PracticeChangeRequest(Base):
    """实训项目更换申请（实训课模块）：项目选定即锁定（决策 5），学生不可
    直接改选；如需更换须提交本申请、由任课老师审批。申请本身不改变实训
    记录任何状态；批准时才把 record.project_id 切到目标项目并把阶段重置
    回 design（旧阶段提交只保留在 record.history 留痕里）；驳回则一切不动。
    同一记录同时只允许一条 pending 申请（接口层校验）。"""
    __tablename__ = "edu_practice_change_request"
    id = Column(Integer, primary_key=True)  # 主键
    record_id = Column(Integer, ForeignKey("edu_practice_record.id"), nullable=False, index=True)  # 所属实训记录
    student_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False, index=True)  # 申请人（学生账号）
    from_project_id = Column(Integer, ForeignKey("edu_practice_project.id"), nullable=True)  # 申请时的原项目（快照）
    to_project_id = Column(Integer, ForeignKey("edu_practice_project.id"), nullable=False)  # 目标项目
    reason = Column(Text, nullable=False)  # 更换理由（学生必填）
    status = Column(String(20), nullable=False, default="pending")  # pending 待审批 / approved 已批准 / rejected 已驳回
    reviewed_by = Column(Integer, ForeignKey("edu_user.id"), nullable=True)  # 审批人账号（任课老师/admin）
    review_note = Column(Text)  # 审批备注（驳回时建议填写）
    created_at = Column(DateTime, default=now)  # 申请时间
    reviewed_at = Column(DateTime, nullable=True)  # 审批时间
    record = relationship("PracticeRecord")  # 所属实训记录对象
    student = relationship("User", foreign_keys=[student_id])  # 申请人对象
    from_project = relationship("PracticeProject", foreign_keys=[from_project_id])  # 原项目对象
    to_project = relationship("PracticeProject", foreign_keys=[to_project_id])  # 目标项目对象


class CourseRedeemCode(Base):
    """课程兑换码（班级邀请码模式）：一门 redeem 课程同一时刻只有一个有效码。

    老师生成新码时旧的 active 码立即置 replaced；老师也可手动停用
    （disabled）。有效期内任意学生凭码兑换报名，不限人数（决策：单码+时效）。
    """
    __tablename__ = "edu_course_redeem_code"
    id = Column(Integer, primary_key=True)  # 主键
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False, index=True)  # 所属课程
    code = Column(String(20), unique=True, nullable=False, index=True)  # 兑换码（10 位大写字母+数字），全局唯一
    status = Column(String(20), nullable=False, default="active")  # active 有效 / disabled 已停用 / replaced 已被新码替代
    expires_at = Column(DateTime, nullable=True)  # 到期时间，空表示不限期
    created_by = Column(Integer, ForeignKey("edu_user.id"), nullable=True)  # 生成者账号（任课老师/admin）
    created_at = Column(DateTime, default=now)  # 生成时间
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最近状态变更时间


class CourseRedemption(Base):
    """兑换记录：每次凭码成功报名落一条，老师端据此看「本码被哪些学生在
    什么时间兑换」的名单。订单侧另有 0 元已支付订单（order_id 关联）。"""
    __tablename__ = "edu_course_redemption"
    id = Column(Integer, primary_key=True)  # 主键
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False, index=True)  # 兑换的课程
    code_id = Column(Integer, ForeignKey("edu_course_redeem_code.id"), nullable=True)  # 所用兑换码行
    code = Column(String(20))  # 所用兑换码快照（码行状态后续会变，名单展示以快照为准）
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 兑换学生
    order_id = Column(Integer, ForeignKey("edu_course_order.id"), nullable=True)  # 同步生成的 0 元订单
    created_at = Column(DateTime, default=now)  # 兑换时间
    user = relationship("User")  # 兑换学生对象


class CourseAssessment(Base):
    """课程知识评估：学生学完一门课程后，由 AI 依据其考试成绩、作业批改、
    章节完成情况生成的掌握度评估报告（同一学生同一课程一份，可重新生成）。"""
    __tablename__ = "edu_course_assessment"
    __table_args__ = (UniqueConstraint("user_id", "course_id", name="uq_assessment_user_course"),)
    id = Column(Integer, primary_key=True)  # 主键
    user_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False, index=True)  # 被评估学生
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False)  # 评估课程
    mastery_score = Column(Integer, default=0)  # 综合掌握度（0-100）
    source = Column(String(20), default="rule-mock")  # llm 真实大模型 / rule-mock 规则评估
    result_json = Column(Text)  # 完整评估 JSON（分项掌握度、薄弱点、建议）
    created_at = Column(DateTime, default=now)  # 生成时间


class TeacherTodoState(Base):
    """教师待办处理状态（教学待办模块）：待办本身由业务数据实时聚合、不落库，
    本表只记录教师对某条待办做过的「延后/忽略」动作，聚合时据此过滤。

    todo_key 是聚合项的稳定标识（如 grade:{submission_id}、
    warning:{course_id}:{student_id}），唯一约束保证一位教师对同一条待办
    只有一行状态；restore（撤销）即删除该行。
    """
    __tablename__ = "edu_teacher_todo_state"
    __table_args__ = (UniqueConstraint("teacher_id", "todo_key",
                                       name="uq_todo_state_teacher_key"),)
    id = Column(Integer, primary_key=True)  # 主键
    teacher_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False, index=True)  # 操作教师账号（admin 操作时为 admin 账号）
    todo_key = Column(String(100), nullable=False)  # 待办稳定标识（聚合端生成，见 teaching.teacher_todos）
    action = Column(String(20), nullable=False)  # defer 延后 / ignore 忽略
    defer_until = Column(DateTime, nullable=True)  # 延后到期时间（defer 时为操作时刻 +24 小时；ignore 为空）
    updated_at = Column(DateTime, default=now, onupdate=now)  # 最近操作时间


class CourseBroadcast(Base):
    """课程广播记录（教师端）：任课老师向本课全体在学学生发一条站内通知时
    落一行留痕（标题/正文/接收人数）；实际通知行在 edu_notification，
    以 broadcast_id 指回本行，广播历史的已读数据此统计。"""
    __tablename__ = "edu_course_broadcast"
    id = Column(Integer, primary_key=True)  # 主键
    course_id = Column(Integer, ForeignKey("edu_course.id"), nullable=False, index=True)  # 广播所属课程
    teacher_id = Column(Integer, ForeignKey("edu_user.id"), nullable=False)  # 发送者账号（任课老师/admin）
    title = Column(String(150), nullable=False)  # 广播标题（即通知标题）
    content = Column(Text)  # 广播正文（即通知正文）
    recipient_count = Column(Integer, default=0)  # 接收人数（发送时有学习记录的学生数快照）
    created_at = Column(DateTime, default=now)  # 发送时间
