# 项目2 前端 — 智慧教育平台（阶段 A+B）

《基于Python的AI实践》个人项目2前端：Vue 3 + Vite + Element Plus + Pinia + Vue Router + Axios，
结构与项目1前端同款（Axios 拦截器带 JWT、Pinia 登录态、主布局）。

## 启动

后端先启动（端口 **8001**，避免与项目1后端的 8000 冲突；vite 代理 `/api → http://localhost:8001` 已对齐）：

```bash
cd ../backend
.venv/bin/uvicorn app.main:app --port 8001
```

前端：

```bash
cd frontend
npm install
npm run dev     # http://localhost:5174
npm run build   # 生产构建到 dist/
```

## 演示账号（后端种子数据）

| 账号 | 密码 | 角色 | 可见功能 |
|---|---|---|---|
| admin | admin123 | 管理员 | 全部 + 后台（讲师/用户/订单管理、上下架、申请审核、重置密码） |
| teacher | teacher123 | 教师 | 后台课程/职位管理（建课编辑、上下架）、讲师列表 |
| student | student123 | 学生 | 选课学习、收藏、订单、申请职位（已预置学习/收藏/订单数据） |

课程/职位列表与详情游客可浏览，写操作（收藏/学习/评论/申请）需登录。

## 页面清单

- `/login` 登录/注册
- `/courses` 课程广场：类别/技术体系/技术方向/等级/免费多维筛选 + 时间/人数/评分排序 + 课程名/讲师名搜索
- `/courses/:id` 课程详情：简介/目录/讲师/评论（列表+发表）、收藏、开始学习（付费课下单→模拟支付→开始学习）
- `/my/learning` 我的学习：学习记录与进度条（可更新进度）、我的收藏（课程+职位）、我的订单（待支付可继续支付）
- `/jobs` 实习就业：分类/城市筛选 + 岗位名/公司名搜索
- `/jobs/:id` 职位详情：职责/要求/公司、收藏、申请职位（提交简历文本/链接）
- `/my/applications` 我的申请：进度状态与审核评语
- `/profile` 个人中心：改资料（昵称/头像/专业/邮箱/电话）、改密
- `/admin` 后台管理：课程上下架与建课编辑、讲师管理、职位上下架与建职编辑、申请审核、订单管理、用户管理（admin 为主，teacher 可见课程/职位管理）
- `/ai/chat` `/ai/path` `/ai/grade` `/ai/report` AI 学习助手真页面（阶段 C 已上线，调用 /api/ai 接口，页首按后端 source 标注 llm / rule-mock 模式）
- `/ai/interview` 数字人 AI 面试（阶段 D 基础层已上线）：选职位（职位详情页「申请 AI 面试」按钮带 job_id 跳入）或选方向开始；左侧 CSS/SVG 数字人形象（说话时声波+口型动效）+ 浏览器 SpeechSynthesis 朗读题目（可重播/可关）；打字作答，浏览器支持 webkitSpeechRecognition 时显示「语音作答」按钮、不支持时隐藏并提示打字；低分题会追问一次；结束出总分仪表+逐题评语+总体建议，左侧历史列表可点开旧报告。TODO(增强层)：付费数字人视频流 API 未接入，见后端 README。

响应式：Element Plus 栅格 + 媒体查询，手机宽度不溢出（全量移动端细化在阶段 E）。

验证记录见 VERIFY.md。
