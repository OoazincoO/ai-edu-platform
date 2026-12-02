# 验证记录（2026-11-30 实测，阶段 A+B 前端）

环境：Node v24.22.1 / npm 10.9.4，Vite 5.4.21。后端按 README 在 **8001** 端口启动
（`uvicorn app.main:app --port 8001`，8000 留给项目1），前端 vite 代理 `/api → http://localhost:8001`。

## 构建 ✅
- `npm install`：82 个包安装成功。
- `npm run build`：通过，产物含全部页面 chunk（Login / Courses / CourseDetail / MyLearning /
  Jobs / JobDetail / MyApplications / Profile / Admin / AiPlaceholder / MainLayout）。
  仅有 Element Plus 全量引入的主 chunk >500kB 提示（与项目1前端同款现象，不影响运行）。

## 联调 ✅（前端 dev http://localhost:5174，经 vite 代理打后端）
1. 首页 `GET /` → 200。
2. 经代理登录 student：`POST /api/auth/login` 成功，返回 access_token（169 字符）。
3. 经代理课程列表：`GET /api/courses?size=3`（带 token）→ total=9，第一门「AI工程师认证冲刺 / 陈志远」。
4. 筛选字典：`GET /api/courses/filters` → 类别 3（理论/实训/认证）、体系 4、方向 8、等级 3，与后端种子一致。
5. 职位列表：`GET /api/jobs` → total=6。
6. 我的学习：`GET /api/courses/my/learning`（student）→ 2 条（种子预置）。
7. 课程详情：`GET /api/courses/2` → 200。
8. 管理员链路：admin 经代理登录后 `GET /api/admin/teachers` → 3 位讲师；`GET /api/admin/applications` → 200（当前 0 条）。

## 收尾
验证后已停止后端（8001）与前端 dev（5174）服务。日常启动见 README.md。

## 未做 / 说明
- AI 五个入口（智能答疑/学习路径/作业批改/学习报告/数字人面试）为占位页，未调用接口，等阶段 C/D 后端接口。
- 全量移动端细化在阶段 E；本轮已用 Element Plus 栅格 + 媒体查询保证手机宽度不溢出。
- 后端未改动、无需补接口：现有 42 个 API 已覆盖本轮全部页面（含 include_offline 供后台管理列表）。
- 付费课「下单→模拟支付→开始学习」与进度更新、评论、申请审核等写链路已按后端 VERIFY.md
  的实测接口接入页面，浏览器端交互演示时可按 README 演示账号走查。

---

# 验证记录（2026-11-30 实测，阶段 C 前端：AI 学习助手 4 页面）

变更：新增依赖 echarts ^5.5；`src/api/index.js` 增加 aiApi（qa/qaSessions/qaSessionDetail/
learningPath/grade/report）；新增 4 个真页面并替换路由占位（数字人面试仍为占位页，本轮未动）：
- AiChat.vue（/ai/chat）：课程选择 + 消息气泡聊天 + 历史会话列表/切换/新会话，页首按后端 source 标注模式
- AiPath.vue（/ai/path）：目标/水平/周期表单 → 分阶段卡片，课程可一键收藏/开始学习（复用 courseApi）
- AiGrade.vue（/ai/grade）：题目+代码粘贴或上传 .py/.txt（前端 FileReader 读文本）→ 仪表盘总分、
  三维度进度条、问题/建议列表、参考代码块
- AiReport.vue（/ai/report）：周/月切换，统计卡 + ECharts 饼图（类别时长分布）+ 横向条形图（各课进度）、
  薄弱点表与建议卡，并展示后端返回的口径说明

## 构建 ✅
- `npm run build`：通过，产物新增 AiChat / AiPath / AiGrade / AiReport chunk；
  AiReport 因全量引入 echarts 约 1.0MB（gzip 345KB），主 chunk >500kB 提示同前，不影响运行。

## 联调 ✅（前端 dev http://localhost:5174，经 vite 代理打后端 8001）
1. 前端首页 GET / → 200（注意 vite 只绑 localhost/::1，需用 localhost 而非 127.0.0.1 访问）。
2. 经代理登录 student 成功（token 169 字符）。
3. 经代理 POST /api/ai/qa 问「递归怎么写才不会爆栈？」→ 返回规则模拟回答（命中递归规则）+ session_id。
4. 经代理 GET /api/ai/report?period=week → source=rule-mock、总时长 225 分钟，与后端直连结果一致。

## 收尾
验证后已停止前端 dev（5174）与后端（8001）服务；后端测试数据清理见后端 VERIFY.md 阶段 C 段落。

---

# 验证记录（2026-11-30 实测，阶段 D 前端：数字人 AI 面试页）

变更：`src/api/index.js` 的 aiApi 增加 interviewStart / interviewAnswer / interviewReport /
interviewHistory；新增真页面 `src/views/AiInterview.vue` 并替换路由占位（AiPlaceholder 不再被引用）；
职位详情页「申请 AI 面试」按钮改为带 `job_id` 跳转本页并预选该职位。

页面要点：
- 开始区：按职位（下拉选种子职位）/ 按方向（后端/AI/数据/云/前端/测试/通用）两种出题方式
- 数字人区：CSS/SVG 面试官头像（说话时整图浮动 + 口型开合 + 5 条声波动画），页内标注基础层实现与增强层 TODO；
  题目用浏览器 SpeechSynthesis 朗读（可关语音、可重播，无合成能力时以动效模拟说话状态）
- 面试区：类别标签 + 追问标签、第 x/5 题进度条、上一题得分/评语提示；打字作答，
  支持 webkitSpeechRecognition 的浏览器显示「语音作答」按钮，不支持时隐藏按钮并提示打字
- 结束区：总分仪表盘（el-progress dashboard）+ 等级、逐题得分/评语/我的回答、总体建议；
  左侧历史列表点已完成记录可调 report 接口查看旧报告

## 构建 ✅
- `npm run build`：通过，产物新增 AiInterview chunk（约 10.6kB）；主 chunk >500kB 提示同前，不影响运行。

## 联调 ✅（前端 dev http://localhost:5174，经 vite 代理打后端 8001）
1. 前端首页 GET / → 200。
2. 经代理登录 student 成功。
3. 经代理 POST /api/ai/interview/start（direction=数据分析）→ 200，返回 session 与第 1 题
   （自我介绍，方向已带入题面），source=rule-mock。
4. 经代理 GET /api/ai/interview/history → 200，返回当前用户的面试记录列表。

## 收尾
验证后已停止前端 dev（5174）与后端（8001）服务；后端数据清理与基线复测见后端 VERIFY.md 阶段 D 段落。

---

# 验证记录（2026-11-30 实测，阶段 E 前端：通知铃铛/提醒页、学习社区、移动端适配细化）

变更：
- `src/api/index.js` 增加 notificationApi（list/generate/read/readAll）与 communityApi（listPosts/createPost/detail/reply/remove）。
- 顶栏（MainLayout）：新增「学习社区」导航项；登录后显示通知铃铛（未读数角标），
  下拉展示最近 8 条通知（未读加粗），点击单条先标已读再跳提醒页，底部「查看全部通知」；
  未读数在路由变化与登录状态变化时刷新。
- 新增 `src/views/Notifications.vue`（/notifications）：通知列表（类型标签/未读高亮+红点/时间），
  点击标已读、「全部标为已读」、「扫描生成提醒」手动触发 generate，分页。
- 新增 `src/views/Community.vue`（/community，游客可浏览）：帖子列表（课程过滤下拉 + 关键词搜索、
  回复数、本人帖可删）、发帖表单（标题/关联课程/内容，支持 ?course_id= 预选课程过滤）。
- 新增 `src/views/CommunityPost.vue`（/community/:id）：帖子详情 + 回复列表 + 回复框，
  本人帖/回复可删，课程标签可跳课程详情。
- 课程详情页新增「学习社区」卡片：按钮带 course_id 跳社区页查看本课程帖子/发帖提问。

## 移动端适配细化（375px 基准，CSS 媒体查询审查为准 — 本环境无浏览器，未做真机/截图核验，如实注明）
检查页面：课程广场、课程详情、职位列表/详情、我的学习、AI 各页（答疑/路径/批改/报告/面试）、社区、后台管理。
改动点：
- MainLayout：640px 以下导航改为单行横向滚动（隐藏滚动条、菜单项不折行），避免顶栏折行挤压；
  通知下拉最大宽度收敛为 min(360px, 92vw)。
- App.vue 全局：640px 以下 el-table 字号 13px 且 max-width:100%（宽表由表格自身横向滚动承接）、
  el-dialog 宽度收敛 min(92vw,560px)、el-select/el-input/el-textarea max-width:100% 防固定宽度溢出、
  分页允许换行居中、img/video/canvas max-width:100%。
- AiReport：ECharts 改为保留实例 + window resize 时 resize()、卸载 dispose；图表容器 width:100%，
  移动端高度 280px→220px，避免 375px 下图表溢出/不变形。
- Community：移动端筛选行占满整行、 select/input 弹性伸缩。
- 其余页面原本即用 el-col xs=24 单列 + card-grid 移动端 1fr 单列，审查确认无固定大宽度元素
  （AiGrade/AiInterview 的 min-width:220px 弹性块在 375px 下可正常换行）。

## 构建 ✅
- `npm run build`：通过，产物新增 Notifications（2.56kB）/ Community（4.56kB）/ CommunityPost（3.07kB）chunk；
  主 chunk 与 AiReport（echarts）>500kB 提示同前，不影响运行。

## 联调 ✅（前端 dev http://localhost:5174，经 vite 代理打后端 8001）
1. 前端首页 GET / → 200。
2. 经代理 GET /api/notifications（student）→ total=5、unread 与后端直连一致（当时为已读后状态 0）。
3. 经代理 GET /api/community/posts → total=1（种子帖）；经代理 POST 发帖（course_id=2）→ 200 返回新帖 id，
   代理链路通知与社区接口均调通（该测试帖已随后端重灌种子清除）。

## 收尾
验证后已停止前端 dev（5174）与后端（8001）服务；后端数据清理与基线复测见后端 VERIFY.md 阶段 E 段落。

## 未做 / 说明
- 移动端为 CSS 审查结论，未在真实 375px 浏览器视口逐页截图核验（本环境无浏览器），后续有浏览器时建议逐页走查一次。
- 通知为站内轮询式（路由变化时刷新角标），未做 WebSocket 实时推送。
