"""接口数据模型模块：定义全部请求入参与响应出参的 Pydantic 模型。

本文件是 FastAPI + SQLAlchemy 后端（端口 8001，默认 SQLite）的
接口契约层：以 In 结尾的类是请求体（FastAPI 自动按它校验类型与
必填项），以 Out 结尾的类是响应体（带 from_attributes 配置，可直接
从 ORM 对象转换）。命名与 models.py 的表一一对应：用户、讲师、课程、
职位、投递，以及 AI 答疑/学习路径/作业批改、数字人面试、通知与
社区问答。系统包含 admin / teacher / student 三种角色，权限不在
本层判断、由路由结合 security 校验；AI 请求的响应经 llm_client 调用
大模型生成、失败时回退规则模拟。
"""
from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

# 邮箱格式（选填字段传了才校验）：最简单的「x@y.z」形态检查（审计#3）
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


# ---- 用户 ----
class RegisterIn(BaseModel):
    """注册请求：用户名与密码必填，其余个人资料选填；密码只在此入参出现，后端哈希后入库，任何 Out 模型都不回传密码。

    校验（审计#3）：用户名 2–50 字符、密码至少 6 位，邮箱选填但传了必须合格式——
    此前空密码/1 字符密码都能注册成功，接口层没有任何可信边界。
    """
    username: str = Field(min_length=2, max_length=50)
    password: str = Field(min_length=6, max_length=128)
    nickname: Optional[str] = None
    major: Optional[str] = None
    email: Optional[str] = Field(default=None, pattern=EMAIL_PATTERN)
    phone: Optional[str] = None

    @field_validator("nickname", "major", "email", "phone", mode="before")
    @classmethod
    def _blank_to_none(cls, v):
        """选填字段留空时前端传空字符串：统一按未填处理（线上实测：邮箱空串被格式校验误杀成 422）。"""
        return None if isinstance(v, str) and v.strip() == "" else v


class LoginIn(BaseModel):
    """登录请求：用户名 + 明文密码，后端校验哈希通过后签发 JWT。"""
    username: str
    password: str


class PasswordIn(BaseModel):
    """修改密码请求：必须同时给出旧密码（先校验本人身份）与新密码（至少 6 位，审计#3）。"""
    old_password: str
    new_password: str = Field(min_length=6, max_length=128)


class PasswordResetRequestIn(BaseModel):
    """邮件找回密码·申请验证码请求：用户名 + 注册邮箱，两者都对上账号才真正发码。

    接口层防账号枚举：无论匹配与否都回同一句通用话术（见 auth 路由），
    本模型只负责格式边界——用户名长度对齐注册口径，邮箱必须合格式。
    """
    username: str = Field(min_length=2, max_length=50)
    email: str = Field(pattern=EMAIL_PATTERN)


class PasswordResetConfirmIn(BaseModel):
    """邮件找回密码·确认重置请求：6 位数字验证码 + 新密码（规则与注册一致，至少 6 位）。"""
    username: str = Field(min_length=2, max_length=50)
    email: str = Field(pattern=EMAIL_PATTERN)
    code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=6, max_length=128)


class ProfileIn(BaseModel):
    """修改个人资料请求：全部选填，只更新前端实际传入的字段。"""
    nickname: Optional[str] = None
    avatar_url: Optional[str] = None
    major: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None


class UserOut(BaseModel):
    """用户响应：对外展示的用户信息，故意不包含 password_hash 等敏感字段。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    nickname: Optional[str] = None
    avatar_url: Optional[str] = None
    major: Optional[str] = None
    role: str
    phone: Optional[str] = None
    email: Optional[str] = None
    status: int
    role_apply_status: str = "none"  # 教师身份申请状态：none/pending/approved/rejected
    role_apply_reason: Optional[str] = None
    role_apply_at: Optional[datetime] = None
    created_at: Optional[datetime] = None


class TeacherApplyIn(BaseModel):
    """教师身份申请请求：学生自助申请教师身份，填申请理由，管理员审核通过后才生效。

    注册默认 student 且角色写死，防自助提权；本接口是唯一的教师身份自助通道。
    """
    reason: str = Field(min_length=2, max_length=500)


class UserAdminIn(BaseModel):
    """管理员编辑用户请求：可改角色与启用状态（status），是普通用户 ProfileIn 不能碰的字段，故单独成一个仅管理员接口用的模型。"""
    nickname: Optional[str] = None
    major: Optional[str] = None
    role: str = "student"
    status: int = 1
    email: Optional[str] = None
    phone: Optional[str] = None


class ResetPasswordIn(BaseModel):
    """管理员重置密码请求：不传新密码时默认重置为 123456，重置后应提醒用户尽快自行修改。"""
    new_password: str = Field(default="123456", min_length=6, max_length=128)


# ---- 讲师 ----
class TeacherIn(BaseModel):
    """讲师新建/编辑请求：name 必填，user_id 选填（绑定登录账号时才传）。"""
    name: str
    title: Optional[str] = None
    org: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    user_id: Optional[int] = None


class TeacherOut(TeacherIn):
    """讲师响应：复用 TeacherIn 的全部字段，仅多返回数据库主键 id。"""
    model_config = ConfigDict(from_attributes=True)
    id: int


# ---- 课程 ----
class ChapterIn(BaseModel):
    """章节新建/编辑请求：嵌套在 CourseIn.chapters 中随课程一并提交。

    duration_minutes 约束（审计#30）：此前可为负数，接口直调能写脏值。
    id（审计#5）：编辑时回传已有章节 id，后端据此原地更新保留 id，
    避免整表替换让学生学习记录的 last_chapter_id 全部悬空；新建章节不传。
    """
    id: Optional[int] = None
    title: str
    sort: int = 1
    duration_minutes: int = Field(default=0, ge=0, le=600)
    video_url: Optional[str] = Field(default=None, max_length=500)  # 章节视频地址，可空
    doc_url: Optional[str] = Field(default=None, max_length=500)  # 章节文档地址，可空


class ChapterOut(ChapterIn):
    """章节响应：多返回章节 id 与所属课程 course_id。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    course_id: int


class CourseIn(BaseModel):
    """课程新建/编辑请求：teacher_id 必填，chapters 可随课程一并提交章节列表（默认空列表）。

    校验（审计#11/#30）：price 不得为负（此前 -100 元课程可建可下单可支付）；
    category/level 走枚举校验，不再靠前端下拉自觉，接口直调写「瞎写等级」会被拒。
    """
    title: str
    category: str = Field(pattern="^(理论|实训|认证)$")  # 理论/实训/认证
    tech_system: Optional[str] = None
    direction: Optional[str] = None
    level: str = Field(default="入门", pattern="^(入门|进阶|高级)$")
    kind: str = Field(default="normal", pattern="^(normal|practice)$")  # 课程类型：普通课程/实训课
    # 报名方式三选一：open 不收费 / paid 收费 / redeem 课程兑换；不传时按 is_free 推导（兼容旧前端）
    enroll_mode: Optional[str] = Field(default=None, pattern="^(open|paid|redeem)$")
    is_free: bool = True
    price: float = Field(default=0, ge=0)
    cover_url: Optional[str] = None
    intro: Optional[str] = None
    teacher_id: int
    chapters: List[ChapterIn] = []
    # 章节大幅缩减保护（审计#5）：编辑后章节数不足原来一半时，后端默认拒绝，
    # 前端二次确认后带 confirm_shrink=true 重提才放行，防一次误操作清掉目录
    confirm_shrink: bool = False


class CourseOut(BaseModel):
    """课程响应：除课程自身字段外，teacher_name 是后端按 teacher_id 关联讲师后补的展示字段，不在课程表内。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    category: str
    tech_system: Optional[str] = None
    direction: Optional[str] = None
    level: Optional[str] = None
    kind: str = "normal"
    enroll_mode: str = "open"
    is_free: bool
    price: float
    cover_url: Optional[str] = None
    intro: Optional[str] = None
    teacher_id: int
    teacher_name: Optional[str] = None
    learner_count: int
    rating: float
    status: int
    created_at: Optional[datetime] = None


class CommentIn(BaseModel):
    """发表评论请求：正文必填，评分默认 5 分（1–5 约束，审计#30）。"""
    content: str
    rating: int = Field(default=5, ge=1, le=5)


class CommentOut(BaseModel):
    """评论响应：nickname 是后端关联评论者后补的展示字段，不在评论表内。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    course_id: int
    rating: int
    content: str
    created_at: Optional[datetime] = None
    nickname: Optional[str] = None


class ProgressIn(BaseModel):
    """上报学习进度请求：progress 为当前总进度，后两项选填（续学章节、本次新增时长）。

    约束（审计#6/#30）：progress 限定 0–100；study_minutes 是增量，必须为正且
    单次不超过 600 分钟——此前负数照单全收，能把累计时长减成负数。
    """
    progress: float = Field(ge=0, le=100)  # 0-100
    last_chapter_id: Optional[int] = None
    study_minutes: Optional[int] = Field(default=None, ge=1, le=600)  # 本次新增学习时长


class LearnRecordOut(BaseModel):
    """学习记录响应：course_title 是后端关联课程后补的展示字段，不在学习记录表内。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    course_id: int
    last_chapter_id: Optional[int] = None
    progress: float
    study_minutes: int
    status: str
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    course_title: Optional[str] = None
    teacher_name: Optional[str] = None  # 首页「继续学习」卡展示用，同样由后端关联补齐
    cover_url: Optional[str] = None  # 课程封面地址快照，供前端 coverFor 解析


class OrderOut(BaseModel):
    """课程订单响应：course_title 是后端关联课程后补的展示字段，不在订单表内。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    order_no: str
    user_id: int
    course_id: int
    amount: float
    status: str
    created_at: Optional[datetime] = None
    paid_at: Optional[datetime] = None
    course_title: Optional[str] = None


class OrderStatusIn(BaseModel):
    """修改订单状态请求：只传目标状态，合法流转由路由层按订单当前状态判断。"""
    status: str  # 待支付/已支付/已取消/已退款


# ---- 职位 ----
class JobIn(BaseModel):
    """职位新建/编辑请求：职位名与公司名必填，公司简介、分类、城市、薪资、职责、要求均选填。"""
    title: str
    company_name: str
    company_intro: Optional[str] = None
    category: Optional[str] = None
    city: Optional[str] = None
    salary: Optional[str] = None
    duties: Optional[str] = None
    requirements: Optional[str] = None


class JobOut(JobIn):
    """职位响应：复用 JobIn 字段，多返回 id、上下架 status 与发布时间。

    source/external_url/synced_at 为实时岗位同步字段：本地岗位 source=local、
    其余为空；remotive 岗位带原文链接，前端据此引导去原文投递。
    """
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: int
    created_at: Optional[datetime] = None
    source: str = "local"
    external_url: Optional[str] = None
    synced_at: Optional[datetime] = None


class ApplyIn(BaseModel):
    """投递职位请求：简历文本与简历文件地址二选一或都传，均可为空由路由层决定是否放行。"""
    resume_text: Optional[str] = None
    resume_url: Optional[str] = None


class ApplicationOut(BaseModel):
    """投递记录响应：job_title 与 company_name 是后端关联职位后补的展示字段，不在投递表内。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    job_id: int
    resume_text: Optional[str] = None
    resume_url: Optional[str] = None
    status: str
    review_remark: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    job_title: Optional[str] = None
    company_name: Optional[str] = None


class ReviewIn(BaseModel):
    """审核投递请求：给出审核结论状态与可选备注，写入投递记录的 status/review_remark。"""
    status: str  # 通过/拒绝/待定
    review_remark: Optional[str] = None


class ShelfIn(BaseModel):
    """上下架请求：课程与职位共用，只传目标 status。"""
    status: int  # 1 上架 / 0 下架


# ---- AI 学习助手（阶段 C）----
class QAIn(BaseModel):
    """AI 答疑请求：question 必填；course_id 选填（带上则结合该课程上下文答疑），session_id 选填（多轮对话时回传以延续上下文）。

    question 长度上限（审计#15）：防止超长输入把 prompt 撑爆、成本失控。
    """
    question: str = Field(max_length=2000)
    course_id: Optional[int] = None
    session_id: Optional[str] = None


class RunCodeIn(BaseModel):
    """代码运行请求（作业批改内嵌环境）：code 为待运行代码，language 为语言。

    长度上限与 code_runner 的静态检查上限保持一致；执行前必过安全检查。
    language 走枚举校验，不支持的语言直接 422，不会落到运行器。
    """
    code: str = Field(max_length=6000)
    language: Literal["Python", "Java", "C", "C++", "JavaScript"] = "Python"


class SnippetIn(BaseModel):
    """代码片段保存请求（AI 编程工坊）：标题 + 语言 + 代码正文。"""
    title: str = Field(min_length=1, max_length=100)
    language: Literal["Python", "Java", "C", "C++", "JavaScript"] = "Python"
    code: str = Field(max_length=6000)


class CodeEditIn(BaseModel):
    """AI 改码请求（AI 编程工坊）：当前代码 + 语言 + 修改指令。

    返回修改后的完整代码与改动说明，前端预览确认后才应用到编辑器。
    """
    code: str = Field(max_length=6000)
    language: Literal["Python", "Java", "C", "C++", "JavaScript"] = "Python"
    instruction: str = Field(min_length=1, max_length=500)


class LearningPathIn(BaseModel):
    """AI 学习路径请求：给出目标方向、当前水平与期望周数，由 AI 生成分阶段学习路径（失败时回退规则模拟）。

    校验（审计#30）：weeks 限定 1–52（此前 weeks=-3 能生成「按 -3 周规划」的胡话），
    level 走枚举，未知水平不再被静默当入门处理。
    """
    goal: str = Field(min_length=1, max_length=100)  # 目标方向 / 目标职位或技能，如「AI 工程师」「机器学习」
    level: str = Field(default="入门", pattern="^(入门|进阶|高级)$")  # 当前水平：入门/进阶/高级
    weeks: int = Field(default=8, ge=1, le=52)  # 期望周期（周），仅用于阶段时长提示


class GradeIn(BaseModel):
    """AI 作业批改请求：题目描述 + 学生代码文本，language 默认 Python，批改结果由 AI 给出（失败时回退规则模拟）。

    长度上限（审计#15）：题目 ≤2000 字、代码 ≤20000 字。
    course_id（审计#13）：可选关联课程，批改记录落库并可按课程被教师查看。
    """
    problem: str = Field(max_length=2000)  # 题目描述
    code: str = Field(max_length=20000)  # 代码文本（前端粘贴或读取 .py/.txt 文件内容后传入）
    language: str = "Python"
    course_id: Optional[int] = None


class GradeRecordOut(BaseModel):
    """AI 批改记录响应（审计#13）：列表展示用摘要 + 完整结果 result（后端解析 result_json 回填）。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    nickname: Optional[str] = None
    course_id: Optional[int] = None
    course_title: Optional[str] = None
    problem: Optional[str] = None
    language: Optional[str] = None
    total: int
    source: str
    created_at: Optional[datetime] = None
    result: Optional[dict] = None


# ---- 数字人 AI 面试（阶段 D，基础层）----
class InterviewStartIn(BaseModel):
    """开启 AI 面试请求：job_id 与 direction 二选一确定出题方向（优先按关联职位，其次按自由方向）。"""
    job_id: Optional[int] = None  # 关联职位时按职位方向出题
    direction: Optional[str] = None  # 无职位时按方向出题，如「后端开发」「AI算法」


class InterviewAnswerIn(BaseModel):
    """提交面试回答请求：用 session_id 定位进行中的面试记录，再附本轮回答内容。"""
    session_id: str  # 面试会话 id（即 edu_interview_record 记录 id 的字符串形式）
    answer: str


# ---- 学习提醒 / 站内通知（阶段 E）----
class NotificationOut(BaseModel):
    """站内通知响应：直接对应通知表字段，is_read 供前端显示未读标记，
    related_type/related_id 供前端点击通知跳转到对应课程/职位（审计#25）。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    type: str
    title: str
    content: Optional[str] = None
    is_read: bool
    broadcast_id: Optional[int] = None
    related_type: Optional[str] = None
    related_id: Optional[int] = None
    created_at: Optional[datetime] = None


# ---- 学习社区（阶段 E）----
class QAPostIn(BaseModel):
    """社区发帖请求：标题与正文必填，course_id 选填（帖子可不关联课程）。"""
    title: str
    content: str
    course_id: Optional[int] = None


class QAReplyIn(BaseModel):
    """社区回复请求：只需正文，父帖由 URL 中的帖子 id 定位，回复记录的 parent_id 指向它。"""
    content: str


class QAPostOut(BaseModel):
    """社区帖子响应：nickname/course_title 为关联补的展示字段，reply_count 为后端统计的回复数，
    like_count/liked_by_me 为点赞统计（审计#24），均不在帖子表内。"""
    model_config = ConfigDict(from_attributes=True)
    id: int
    user_id: int
    course_id: Optional[int] = None
    parent_id: Optional[int] = None
    title: Optional[str] = None
    content: str
    created_at: Optional[datetime] = None
    nickname: Optional[str] = None
    course_title: Optional[str] = None
    reply_count: int = 0
    like_count: int = 0
    liked_by_me: bool = False


class QAPostEditIn(BaseModel):
    """社区帖子编辑请求（审计#24）：主帖可改标题与内容，回复只改内容（title 忽略）。"""
    title: Optional[str] = None
    content: str


# ================= 作业及考试模块（teaching） =================

class AssignmentIn(BaseModel):
    """作业布置/修改请求：课程与标题必填，其余选填。"""
    course_id: int
    title: str
    content: Optional[str] = None
    deadline: Optional[datetime] = None
    total_score: int = 100
    grading_mode: str = "manual"
    status: int = 1


class AssignmentSubmitIn(BaseModel):
    """作业提交请求：正文必填，附件地址选填。"""
    content: str
    attachment_url: Optional[str] = None


class GradeSubmissionIn(BaseModel):
    """教师批改请求：分数与评语。"""
    score: int
    comment: Optional[str] = None


class ExamQuestionIn(BaseModel):
    """题目请求：answer 为正确选项下标数组（判断题 options 固定 [正确, 错误]）。"""
    qtype: str = "single"
    content: str
    options: list[str] = []
    answer: list[int] = []
    score: int = 5


class ExamIn(BaseModel):
    """考试组卷请求：题目随卷一并提交，修改时整卷替换题目。"""
    course_id: int
    title: str
    description: Optional[str] = None
    duration_minutes: int = 0
    deadline: Optional[datetime] = None
    status: int = 1
    questions: list[ExamQuestionIn] = []


class ExamSubmitIn(BaseModel):
    """交卷请求：answers 为 {question_id: [选项下标...]}。"""
    answers: dict[str, list[int]] = {}


class TodoStateIn(BaseModel):
    """教师待办状态操作请求：defer 延后 24 小时 / ignore 长期忽略 / restore 撤销还原。"""
    todo_key: str = Field(min_length=1, max_length=100)
    action: str = Field(pattern="^(defer|ignore|restore)$")


class BroadcastIn(BaseModel):
    """课程广播发送请求：标题与正文即学生收到的通知标题与正文。"""
    title: str = Field(min_length=1, max_length=150)
    content: str = Field(min_length=1, max_length=5000)


# ================= 实训课模块（practice） =================

class PracticeProjectIn(BaseModel):
    """实训项目新建/编辑请求（仅任课老师/admin）：项目名称必填，其余为项目卡片展示字段。"""
    title: str = Field(min_length=1, max_length=200)
    level: Optional[str] = None
    source_type: Optional[str] = None
    year: Optional[int] = None
    description: Optional[str] = None
    deliverables: Optional[str] = None
    sort: int = 1


class PracticeDesignIn(BaseModel):
    """设计方案提交请求：方案正文文本 + 可选方案文件地址（.md/.pdf/.doc/.docx，
    经 /api/uploads/practice 上传后回填，与文本并存）。"""
    design_text: str = Field(min_length=1, max_length=20000)
    design_file_url: Optional[str] = Field(default=None, max_length=500)


class PracticeImplementIn(BaseModel):
    """实现阶段提交请求：电路三件套地址 + 电路说明 + 程序提交。

    程序现行形式为源码工程压缩包（code_archive_url）；code_text 为旧形式，
    保留兼容（旧记录回显、旧客户端提交），两者至少其一由确认门控校验。"""
    circuit_preview_url: str = Field(min_length=1, max_length=500)
    circuit_source_url: str = Field(min_length=1, max_length=500)
    circuit_netlist_url: str = Field(min_length=1, max_length=500)
    circuit_desc: Optional[str] = Field(default=None, max_length=5000)
    code_text: Optional[str] = Field(default=None, max_length=20000)
    code_archive_url: Optional[str] = Field(default=None, max_length=500)


class PracticeFinalIn(BaseModel):
    """作品提交请求：作品文件地址列表（至少一个）+ 作品说明。"""
    files: List[str] = Field(min_length=1)
    note: Optional[str] = Field(default=None, max_length=5000)


class PracticeScoreIn(BaseModel):
    """教师评分请求：最终作品得分（0-100）与评语。"""
    score: int = Field(ge=0, le=100)
    comment: Optional[str] = None


class PracticeChangeRequestIn(BaseModel):
    """提交实训项目更换申请请求：目标项目 + 更换理由（必填）。"""
    to_project_id: int
    reason: str = Field(min_length=1, max_length=1000)


class PracticeChangeReviewIn(BaseModel):
    """教师审批实训项目更换申请请求：是否批准 + 审批备注（驳回时建议填写）。"""
    approved: bool
    note: Optional[str] = Field(default=None, max_length=1000)


# ================= 课程兑换码（redeem） =================

class RedeemCodeGenerateIn(BaseModel):
    """生成/重置兑换码请求：到期时间（ISO 格式），不传表示不限期。"""
    expires_at: Optional[datetime] = None


class RedeemIn(BaseModel):
    """学生兑换请求：只凭兑换码找课报名（班级邀请码模式）。"""
    code: str = Field(min_length=1, max_length=20)
