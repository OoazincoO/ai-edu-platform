# 项目2 后端 — 智慧教育平台（+ AI 学习助手，阶段 A+B）

《基于Python的AI实践》个人项目2后端：FastAPI + SQLAlchemy + Pydantic，脚手架与项目1同款。
开发默认 SQLite 零配置启动；设置环境变量 `DATABASE_URL` 可切换 MySQL8。
已完成阶段 A（用户+课程）+ B（就业+后台+订单）+ C（AI 学习助手 4 功能）+ D（数字人 AI 面试基础层）；社区/提醒接口（E）下一轮，相关表已先建好，`app/llm_client.py` 为统一大模型封装入口。

## 启动

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --port 8000
```

- 接口文档（Swagger）：http://127.0.0.1:8000/docs
- 首次启动自动建表并写入种子数据（用户表为空时）。
- 切换 MySQL：`DATABASE_URL=mysql+pymysql://user:pass@127.0.0.1:3306/edu_ai?charset=utf8mb4`

## 演示账号（种子数据）

| 账号 | 密码 | 角色 | 说明 |
|---|---|---|---|
| admin | admin123 | 管理员 | 后台：讲师/用户/订单管理、上下架、申请审核、重置密码 |
| teacher | teacher123 | 教师（陈志远） | 可新建/编辑课程与职位 |
| student | student123 | 学生 | 已预置：2 门在学课程、1 条收藏、1 笔已支付订单、1 条通知 |

种子样例：讲师 3 位、课程 9 门（理论/实训/认证各 3，含免费与付费、AI/大数据/云计算/软件工程体系、入门/进阶/高级）、每门 3 章、职位 6 个。

## 权限模型

JWT 登录（`POST /api/auth/login` 取 token，后续请求带 `Authorization: Bearer <token>`）。
角色三类：student / teacher / admin。公开接口（课程/职位列表与详情）游客可看，带 token 时附带个人收藏/学习/申请状态；写操作按角色校验（建课限 teacher/admin，后台管理限 admin 等）。

## 接口概览（共 42 个 API 操作，不含 / 与 /health）

- 认证/用户 5：注册、登录、当前用户、改资料（昵称/头像URL/专业）、改密（已登录）；管理员重置密码在后台
- 课程 15：列表（类别/体系/方向/等级/免费多维筛选 + 上架时间/报名人数/评分排序 + 课程名/讲师名搜索）、筛选字典、详情（目录/讲师/评论）、新建/编辑/删除、收藏（切换）、开始学习（免费直学生成学习记录；付费生成待支付订单）、模拟支付、进度更新、我的学习/我的订单/我的收藏、发表评论（自动刷新课程评分）
- 就业 10：列表（分类/城市筛选 + 岗位名/公司名搜索）、分类字典、详情、收藏（切换）、申请（简历文本/URL，防重复）、我的申请、我的收藏、新建/编辑/删除
- 后台 12（admin 为主）：讲师 CRUD×4、用户列表/编辑/重置密码、课程上下架、订单列表/改状态、职位上下架、申请列表/审核（通过/拒绝/待定）

## 数据表（14 张）

edu_user、edu_teacher、edu_course、edu_course_chapter、edu_course_order、edu_learn_record、edu_favorite（课程/职位多态）、edu_comment、edu_job（公司信息并入字段）、edu_job_application、edu_ai_chat_log（阶段C用）、edu_interview_record（阶段D用）、edu_notification（阶段E用）、edu_qa_post（阶段E用，parent_id 自引用回复）

## AI 接入点

`app/llm_client.py` 是统一大模型调用入口（与项目1同款）：设置环境变量 `LLM_API_KEY` 后在 `generate()` 中补真实调用（文件内有 TODO 标注）。不要把真实 Key 写进代码或仓库。

## 数字人 AI 面试（阶段 D · 基础层）

接口（均需登录，挂在 `app/routers/ai.py`，出题/评估同为 llm 优先、rule-mock 降级，返回带 `source`）：

- `POST /api/ai/interview/start`：入参 `job_id`（按职位分类/标题出题）或 `direction`；在 `edu_interview_record` 建记录，会话状态（题面/作答/得分）存 `qa_json`，返回 session（session_id = 记录 id）与第 1 题
- `POST /api/ai/interview/answer`：入参 `session_id + answer`；规则模拟评估本题（关键词覆盖/长度/结构），得分 <55 且未追问过时返回一次追问（追问答按 原40%+追问60% 合并计分）；一场共 5 题（自我介绍/基础技术/项目经历/职位相关/综合素质），答完返回 `finished=true` 与报告，总分与报告摘要落 `score` / `report_text`
- `GET /api/ai/interview/{session_id}/report`：总分、等级、各题得分与评语、总体建议（未完成返回 400）
- `GET /api/ai/interview/history`：我的面试历史

基础层数字人形态：前端 CSS/SVG 头像 + 浏览器 SpeechSynthesis 朗读 + 可选语音识别，不接任何付费服务。

TODO(增强层，未做)：接入付费数字人 API（如腾讯智影/硅基智能/火山引擎数字人）实现真人口型视频流、实时语音对话与表情反馈；接入时只需替换前端形象区与出题/评估通道，现有接口与 `edu_interview_record` 数据结构不变。真实 Key 只走环境变量，不写代码、不进仓库。

## 目录

```
app/
  main.py        入口：建表、种子、挂载路由
  config.py      DATABASE_URL / JWT 配置（环境变量）
  database.py    引擎与会话
  models.py      14 张表 ORM 模型
  schemas.py     Pydantic 入/出参
  security.py    密码哈希、JWT、三角色校验、可选登录
  seed.py        种子数据
  llm_client.py  大模型调用封装入口（TODO 接入点，阶段C使用）
  routers/       auth / courses / jobs / admin
```

验证记录见 VERIFY.md。
