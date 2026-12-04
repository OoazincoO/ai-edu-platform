# AI 教育平台（全量版）

一套带 AI 智能体的在线教育平台：课程学习、选课支付、就业投递、学习社区一站打通，接入真实大模型提供 AI 答疑、学习路径规划、作业批改、学习报告、模拟面试五项智能服务。已完成开发并部署上线。

## 功能一览

- **课程与学习**：课程列表 / 详情、章节目录、选课与模拟支付、章节完成驱动的学习进度、课程评价与收藏
- **AI 学习助手**（DeepSeek）：课程答疑（多轮上下文）、个性化学习路径、AI 作业批改（落库可回看）、学习报告、模拟面试（SVG 数字人形象 + 浏览器语音朗读出题、关键词评分、可断点续答）；全部带来源标记（真实大模型 / 规则降级），名实一致
- **教师身份申请**：注册账号默认为学生；教师身份采用申请制——用户在个人中心提交申请，管理员在独立的「教师申请」页面审核，通过后即时升级为教师并自动创建讲师档案，审核结果以站内通知告知
- **就业**：职位浏览、投递与改投、审核结果站内通知
- **社区与通知**：发帖 / 评论 / 点赞、帖子治理；学习提醒定时生成、通知带关联跳转
- **三级角色**：学生 / 教师 / 管理员，接口按归属严格校验；教师可查看本人课程学员名单

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + Vite + Element Plus + ECharts + Pinia（5174 端口） |
| 后端 | FastAPI + SQLAlchemy + Pydantic（8001 端口，75 个 API 接口，17 张数据表） |
| 数据库 | SQLite（默认，首次启动自动建表并自动补齐新列）；连接串可切换 MySQL（未实测） |
| AI | DeepSeek（OpenAI 兼容协议），大模型增强 + 规则引擎保底双通道 |
| 测试 | pytest 61 个用例，全部通过 |

## 快速开始

后端（Python 3.12）：

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --port 8001
```

前端（Node.js）：

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5174
```

## 演示账号

种子数据内置三个演示账号（初始密码见 `backend/app/seed.py`）：

| 账号 | 角色 |
|---|---|
| admin | 管理员 |
| teacher | 教师 |
| student | 学生 |

普通注册账号默认为学生角色；教师角色通过「个人中心 → 申请教师身份 → 管理员审核」开通，不开放注册时自选角色，防止自助提权。

## 接入真实大模型（可选）

启动后端前设置三个环境变量（不设置则自动以降级模式运行，功能完整、结果由规则引擎生成并如实标注）：

```bash
set LLM_API_KEY=<你的 DeepSeek Key>
set LLM_BASE_URL=https://api.deepseek.com
set LLM_MODEL=deepseek-flash
```

请勿把真实 Key 提交进仓库。

## 测试

```bash
cd backend
python -m pytest tests -q     # 61 passed
```

## 项目说明

- 本项目已完成一轮 31 条使用流程审计与逐条修复（见仓库内《项目2-使用流程审计报告-20261202.md》与《项目2-优化实施说明-20261202.md》），修复均有独立 git 提交可追溯。
- 如实边界：支付为模拟支付；邮件找回密码未接入（由管理员重置代替）；学习提醒为应用内定时线程；移动端为 CSS 层适配、未做真机逐页核验；MySQL 未实测；未做 Docker 化。
