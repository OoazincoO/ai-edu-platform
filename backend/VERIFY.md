# 验证记录（2026-11-30 实测，阶段 A+B）

环境：Python 3.12.3，venv 安装 requirements（FastAPI 0.165.0 / SQLAlchemy 2.1.9），
`uvicorn app.main:app --port 8012`，SQLite 默认库。验证脚本共 48 项检查，全部 OK（脚本断言含状态码与关键数据）。

## 关键链路 ✅
1. 注册/登录：新用户注册 200、重名 400；admin/teacher/student 三账号登录 200，错误密码 401；GET /me、PUT /profile（改昵称/专业）200。
2. 课程筛选搜索：`?category=理论` total=3；`?tech_system=AI&is_free=false&sort_by=rating` 返回 3 门且按评分降序（4.9/4.9/4.8）；按讲师名「陈志远」搜索 total=4；按课程名「Spark」total=1；/filters 返回三类/四体系/八方向/三等级。
3. 详情/收藏/评论：课程 2 详情含 3 章目录、讲师陈志远、种子评论 1 条；收藏课程 3 后「我的收藏」=2（种子 1+新 1）；发表评论 200 且课程评分自动刷新。
4. 开始学习：免费课（K8s实训）POST /start 直接生成学习记录，PUT /progress 到 40% 成功；付费课（深度学习实战）/start 返回待支付订单 → POST /orders/{id}/pay 模拟支付成功 → 学习记录生成；「我的学习」共 4 条（含种子 2 条）、「我的订单」2 笔均已支付。
5. 职位申请：`?category=后端开发` total=1；按公司名「智言」搜索 total=1；收藏职位 2 成功；申请职位 1（简历文本）200、重复申请 400；「我的申请」可见待审核状态。
6. 后台审核：admin PUT /applications/{id}/review 置「通过」+评语，学生端复查状态已变；职位 6 下架后公开列表 total 6→5，复架恢复；课程 9 下架/上架 200；讲师新建 200；订单列表、用户列表（按 role 筛）200；管理员重置 student 密码 200。
7. 权限校验：student 调 GET /api/admin/users → 403；student 建课 → 403；teacher 建课 200（后由 admin 删除清理）。
8. 改密链路：tester 已登录改密 200，新密码可登录。

## 接口计数
OpenAPI 统计：36 条路径、44 个操作，其中 API 操作 42 个（另 2 个为 / 与 /health）。

## 收尾
验证产生的测试数据已清除：删除 edu.db 后重新启动，种子重灌干净并复测（课程 total=9、职位 total=6、student 登录正常），服务已停止。日常启动直接按 README 命令即可，edu.db 会自动重建。

## 未做（下一轮）
- AI 学习助手 4 接口（答疑/学习路径/作业批改/学习报告）— 阶段 C，llm_client 封装已留好
- 数字人 AI 面试 — 阶段 D（interview_record 表已建）
- 学习社区问答与站内通知接口 — 阶段 E（qa_post / notification 表已建，种子各有 1 条演示数据）
- 密码邮件找回 — 需接入邮件服务，代码内 TODO 已标注；当前用已登录改密 + 管理员重置兜底
- 前端页面、Docker Compose — 后续阶段

---

# 验证记录（2026-11-30 实测，阶段 C：AI 学习助手 4 功能）

环境：同上 venv，`uvicorn app.main:app --port 8001`（8001 为项目2约定端口），SQLite 默认库，
未配置 LLM_API_KEY，全部走规则模拟（source=rule-mock）。新增文件 `app/routers/ai.py`，
入参 schema 追加在 `app/schemas.py`，`main.py` 已挂载 ai 路由。

## 新增接口（6 个操作）
- POST /api/ai/qa（智能答疑，可选 course_id/session_id）
- GET /api/ai/qa/sessions（历史会话列表）、GET /api/ai/qa/sessions/{session_id}（会话详情）
- POST /api/ai/learning-path（学习路径推荐）
- POST /api/ai/grade（作业自动批改）
- GET + POST /api/ai/report?period=week|month（学习报告）

## 实测 ✅
1. 答疑多轮：student 登录后 POST /qa 问「什么是梯度下降？」(course_id=1) → 返回 session_id 与
   结合课程《Python编程基础》简介/目录的回答（source=rule-mock），对话已写入 edu_ai_chat_log；
   第二轮带同一 session_id 追问「那它和过拟合有什么关系？举例说说」→ 回答引用了上一轮问题并
   命中过拟合规则；GET /qa/sessions 返回该会话（4 条消息），详情接口返回 user/assistant×2 顺序正确。
2. 未登录调 /qa → 401，符合预期。
3. 学习路径：POST goal=「AI 工程师 / 机器学习」、level=入门、weeks=8 → 返回 3 个阶段
   （基础入门/核心进阶/实战与认证），每阶段含 course_id、推荐理由与预计时长（章节时长折算）；
   已在学课程在理由中标注当前进度（Python编程基础 60%、机器学习导论 20%），已学完课程单列剔除。
4. 作业批改：提交两数之和题目 + 嵌套循环 print 版代码 → 总分 77，维度分 正确性82/规范80/效率65，
   问题列表命中「无 return、嵌套循环 O(n²)、无注释」，建议与参考优化代码片段（哈希骨架）均返回。
5. 学习报告：GET ?period=week → 总时长 225 分钟、课程 2 门、平均进度 40%，类别分布（理论 225 分钟）、
   技术体系分布、薄弱点 1 条（机器学习导论进度 20%）与口径说明 note 均齐全；POST ?period=month 同样 200。
6. OpenAPI 中 /api/ai 路径共 6 条，与上面一致。

## 收尾
验证产生的答疑会话数据已清除：删除 edu.db 后重新启动，种子重灌干净并复测
（课程 total=9、student 的 /qa/sessions 为空、报告回到种子基线 225 分钟/平均 40%），服务已停止。

## 未做（下一轮）
- 真实大模型调用：llm_client.generate() 的 TODO 入口保留，配置 LLM_API_KEY 后在该处补 HTTP 调用即可，
  4 功能均已预留 llm 优先、失败降级 rule-mock 的分支；本轮未写任何 Key、未调外部付费 API。
- 数字人 AI 面试 — 阶段 D（本轮未动）；社区/提醒 — 阶段 E。

---

# 验证记录（2026-11-30 实测，阶段 D：数字人 AI 面试 · 基础层）

环境：同上 venv，`uvicorn app.main:app --port 8001`，SQLite 默认库，
未配置 LLM_API_KEY，全部走规则模拟（source=rule-mock）。实现位于 `app/routers/ai.py`
新增第 5 节，入参 schema（InterviewStartIn / InterviewAnswerIn）追加在 `app/schemas.py`；
会话状态存 `edu_interview_record.qa_json`，结束时总分落 `score`、报告摘要落 `report_text`。

## 新增接口（4 个操作）
- POST /api/ai/interview/start（job_id 按职位方向出题，或 direction 按方向出题；返回 session 与第 1 题）
- POST /api/ai/interview/answer（逐题作答，规则模拟评估：关键词覆盖/长度/结构；<55 分触发一次追问，追问答按 原40%+追问60% 合并）
- GET /api/ai/interview/{session_id}/report（总分/等级/各题得分评语/总体建议；未完成 400）
- GET /api/ai/interview/history（我的面试历史）

## 实测 ✅（脚本跑完一整场）
1. 未登录 POST /interview/start → 401。
2. student 登录后按职位开始（job_id=1，Python后端开发实习生 · 广州云启科技有限公司）→ 返回
   session 与第 1 题（自我介绍，题目带职位信息），source=rule-mock。
3. 逐题提交 5 段结构化长答 → 每题即时返回 evaluation（得分 91/99/95/100/100），
   第 5 题答完返回 finished=true 与完整 report：总分 97、等级「优秀」、5 题均有得分与评语、建议 3 条。
4. GET /{session_id}/report 复查 → 200，总分与结束时一致；GET /interview/history → 最新一条
   status=已完成、score=97。
5. 异常分支：按方向开始（direction=AI算法）后空答 → 400；未完成时看报告 → 400；
   短答「我会。」→ 得分 32 并返回 follow_up=true 的追问（不计入 5 题进度）。

## 收尾
验证数据已清除：删除 edu.db 后重新启动，种子重灌干净并复测基线
（课程 total=9、职位 total=6、student 的面试历史为空、答疑会话为空），服务已停止。

## 未做（增强层，仅 TODO 说明）
- 付费数字人 API（真人口型视频流/实时语音对话）未接入：后端 ai.py 阶段 D 段首与 README
  「数字人 AI 面试」节均留 TODO，接口与表结构保持不变可平滑替换；本轮未写任何 Key、未调外部付费 API。
- 真实大模型出题/评估：llm_client.generate() 的 TODO 入口保留，本轮未配置 Key。

---

# 验证记录（2026-11-30 实测，阶段 E 后端：学习提醒 + 学习社区）

环境：同上 venv，`uvicorn app.main:app --port 8001`，SQLite 默认库。
新增 `app/routers/notifications.py`、`app/routers/community.py` 并在 main.py 注册；
schemas.py 追加 NotificationOut / QAPostIn / QAReplyIn / QAPostOut；
models.py 仅给 QAPost 补 user/course relationship（不改表结构）。
未改动 project1-group。

## 新增接口
学习提醒：
- GET /api/notifications（我的通知分页 + unread_count）
- PUT /api/notifications/{id}/read（仅本人，他人/不存在 404）
- PUT /api/notifications/read-all（返回 updated 条数）
- POST /api/notifications/generate（手动触发扫描模拟定时任务；核心逻辑
  generate_notifications_for_user(db, user) 与触发方式解耦，代码已注明生产可用
  APScheduler/cron 定时调用同一函数）
  生成规则：学习记录 ≥7 天未更新且 progress<100 →「计划到期」停滞提醒；
  收藏课程在收藏后有更新（章节表无 updated_at，以课程 created_at 晚于收藏时间为
  代理口径，代码已注明）或收藏后上架同方向新课 →「课程更新」提醒；
  同 type+title 未读通知去重。
学习社区：
- GET /api/community/posts（仅主帖，course_id 过滤 + 标题/内容 keyword，带 reply_count/作者昵称/课程名，游客可读）
- POST /api/community/posts（登录，可关联课程）
- GET /api/community/posts/{id}（主帖 + 全部回复正序；传回复 id 自动定位主帖）
- POST /api/community/posts/{id}/reply（登录，回复统一挂主帖一层）
- DELETE /api/community/posts/{id}（仅本人，他人 403；删主帖连带删回复）

## 实测 ✅
1. 通知基线：student 登录 → GET /api/notifications total=1、unread=1（种子演示通知「欢迎来到智慧教育平台」）。
2. 生成链路：为构造触发条件，直接改库把 student 两条学习记录 updated_at 置为 10 天前、
   收藏 created_at 置为 90 天前 → POST /generate 返回 created=4：
   停滞提醒 ×2（Python编程基础 60%、机器学习导论 20%，文案含停滞天数与当前进度）、
   收藏课程更新提醒 ×1（机器学习导论）、同方向新课推荐 ×1（AI工程师认证冲刺，方向同为机器学习）；
   unread_count=5。再次 POST /generate → created=0（未读去重生效）。
3. 已读链路：PUT /notifications/2/read → is_read=true，列表 unread 5→4；
   PUT /notifications/999/read → 404；PUT /read-all → updated=4，unread=0。
4. 社区链路：POST 发帖（关联 course_id=1）→ 200 带 nickname/course_title；
   POST /posts/{id}/reply → 回复 parent_id=主帖 id；GET 详情 → post + replies 1 条、reply_count=1；
   列表 course_id=1 过滤 total=2（种子帖+新帖），keyword=装饰器 命中 1 条；
   teacher 删 student 回复 → 403；本人删回复后详情 replies=0，本人删主帖后详情 → 404；
   未登录发帖 → 401。

## 收尾
验证数据已清除：删除 edu.db 后重新启动，种子重灌干净并复测基线
（课程 total=9、通知 total=1 且未读=1、社区帖 total=1，均为种子演示数据；
干净种子下 POST /generate 返回 created=0，因学习记录与收藏均为新建未达触发条件），服务已停止。

## 未做 / 说明
- 真实定时调度（APScheduler/cron）未接入，仅以手动触发接口模拟，生成函数已解耦可直接挂调度。
- 章节级更新时间：edu_course_chapter 无 updated_at 字段，收藏更新提醒暂以课程维度时间代理（代码注释已注明）。
