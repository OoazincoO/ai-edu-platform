<!-- 页面用途：平台首页（仪表盘布局）：顶部问候行 + KPI 数据条 + 主网格（左：今日待办/快捷入口，右：继续学习/错题本） + 精选课程 + 热门岗位 + AI 助手入口，数据全部来自现有课程/岗位/待办/错题接口 -->
<template>
  <div class="page home">
    <!-- 顶部问候行：压缩为一行小标题，右侧保留课程搜索（提交后跳课程广场并带上关键词） -->
    <section class="dash-head">
      <div class="dash-head-text">
        <h1 class="dash-greeting">{{ greeting }}<span v-if="displayName">，{{ displayName }}</span></h1>
        <p class="dash-sub">{{ headSub }}</p>
      </div>
      <div class="dash-search">
        <el-input v-model="keyword" placeholder="搜课程名 / 讲师名" clearable @keyup.enter="goSearch">
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-button class="hero-btn" @click="goSearch">搜索课程</el-button>
      </div>
    </section>

    <!-- KPI 数据条（仅学生）：在学课程 / 待办事项 / 错题总数 / 整体学习进度，全部由现有接口汇总 -->
    <section v-if="isStudent" class="kpi-row">
      <div v-for="k in kpis" :key="k.key" class="kpi-tile">
        <span class="kpi-bar" :style="{ background: k.color }"></span>
        <span class="kpi-icon" :style="{ background: k.soft, color: k.color }"><el-icon :size="20"><component :is="k.icon" /></el-icon></span>
        <span class="kpi-text">
          <span class="kpi-num">{{ k.value }}</span>
          <span class="kpi-label">{{ k.label }}</span>
        </span>
      </div>
    </section>

    <!-- 主网格（仅学生）：左宽右窄双列，窄屏自动单列 -->
    <div v-if="isStudent" class="dash-grid">
      <div class="dash-col">
        <!-- 今日待办面板：沿用待办列表（今日焦点高亮、点击跳 teaching 对应页签） -->
        <section class="panel">
          <div class="panel-head">
            <h2 class="panel-title">今日待办</h2>
            <span class="panel-sub">按截止时间排序，先完成最近的一项</span>
            <span class="panel-badge">{{ todos.length }} 项</span>
          </div>
          <div v-if="todos.length" class="todo-list">
            <div v-for="(t, i) in todos" :key="t.type + '-' + t.id" :class="['todo-item', { focus: i === 0 }]" @click="goTodo(t)">
              <el-tag v-if="i === 0" type="danger" size="small">今日焦点</el-tag>
              <el-tag size="small" :type="t.type === 'assignment' ? 'warning' : 'success'">{{ t.type === 'assignment' ? '作业' : '考试' }}</el-tag>
              <span class="todo-title">{{ t.title }}</span>
              <span class="todo-course">{{ t.course_title || '' }}</span>
              <span class="todo-deadline">{{ t.deadline ? '截止 ' + fmtTime(t.deadline) : '不限期' }}</span>
              <el-tag v-if="t.overdue" type="danger" size="small" effect="dark">已过期</el-tag>
            </div>
          </div>
          <el-empty v-else description="没有待办，全部完成了" :image-size="56" />
        </section>

        <!-- 快捷入口面板：四大入口紧凑横排小卡，跳转与原入口卡一致 -->
        <section class="panel">
          <div class="panel-head"><h2 class="panel-title">快捷入口</h2></div>
          <div class="entry-row">
            <div v-for="e in entryCards" :key="e.no" class="entry-mini" @click="router.push(e.to)">
              <span class="entry-mini-icon"><el-icon :size="18"><component :is="e.icon" /></el-icon></span>
              <span class="entry-mini-name">{{ e.name }}</span>
              <span class="entry-mini-desc">{{ e.desc }}</span>
            </div>
          </div>
        </section>
      </div>

      <div class="dash-col">
        <!-- 继续学习面板：最近课程大卡 + 其余在学课程进度小行 -->
        <section class="panel">
          <div class="panel-head">
            <h2 class="panel-title">继续学习</h2>
            <el-button text class="more-btn" @click="router.push('/my/learning')">全部课程<el-icon class="el-icon--right"><ArrowRight /></el-icon></el-button>
          </div>
          <div v-if="contCourse" class="cont-body">
            <img v-if="coverFor({ cover_url: contCourse.cover_url, title: contCourse.course_title })" class="cont-cover"
              :src="coverFor({ cover_url: contCourse.cover_url, title: contCourse.course_title })" :alt="contCourse.course_title" loading="lazy" />
            <h3 class="cont-title">{{ contCourse.course_title }}</h3>
            <p class="meta">讲师：{{ contCourse.teacher_name || '-' }} · {{ contCourse.status }}</p>
            <el-progress type="circle" :percentage="Math.round(contCourse.progress || 0)" :width="84" class="cont-ring" />
            <el-button type="primary" class="cont-btn" @click="router.push(`/courses/${contCourse.course_id}`)">继续学习</el-button>
          </div>
          <el-empty v-else description="还没有学习记录，去选一门课开始吧" :image-size="56" />
          <div v-if="moreCourses.length" class="cont-more">
            <div v-for="r in moreCourses" :key="r.course_id" class="cont-row" @click="router.push(`/courses/${r.course_id}`)">
              <span class="cont-row-name">{{ r.course_title }}</span>
              <el-progress :percentage="Math.round(r.progress || 0)" :stroke-width="6" class="cont-row-bar" />
              <span class="cont-row-pct">{{ Math.round(r.progress || 0) }}%</span>
            </div>
          </div>
        </section>

        <!-- 错题本面板：错题总数 + 最近错题标题预览 + 进入按钮 -->
        <section class="panel">
          <div class="panel-head">
            <h2 class="panel-title">错题本</h2>
            <el-button text class="more-btn" @click="router.push('/my/wrong-book')">进入错题本<el-icon class="el-icon--right"><ArrowRight /></el-icon></el-button>
          </div>
          <div class="wrong-body">
            <div class="wrong-total"><span class="wrong-num">{{ wrongTotal }}</span><span class="wrong-unit">道错题待复盘</span></div>
            <div v-if="wrongItems.length" class="wrong-list">
              <div v-for="it in wrongItems" :key="it.exam_id + '-' + it.question_id" class="wrong-item" @click="router.push('/my/wrong-book')">
                <span class="wrong-q">{{ it.content }}</span>
                <span class="wrong-from">{{ it.course_title || '' }} · {{ it.exam_title || '' }}</span>
              </div>
            </div>
            <p v-else class="wrong-none">暂无错题，做过的考试都答对了，继续保持</p>
          </div>
        </section>
      </div>
    </div>

    <!-- 精选课程：按评分取前 4 门，卡片样式与课程广场一致 -->
    <section class="block">
      <div class="block-head">
        <h2 class="block-title">精选课程</h2>
        <el-button text class="more-btn" @click="router.push('/courses')">查看全部<el-icon class="el-icon--right"><ArrowRight /></el-icon></el-button>
      </div>
      <div v-loading="loadingCourses" class="card-grid">
        <el-card v-for="c in topCourses" :key="c.id" class="course-card" shadow="hover" @click="router.push(`/courses/${c.id}`)">
          <img v-if="coverFor(c)" class="cover-img" :src="coverFor(c)" :alt="c.title" loading="lazy" />
          <div v-else class="cover">{{ c.title.slice(0, 2) }}</div>
          <h3 class="c-title">{{ c.title }}</h3>
          <div class="tags">
            <el-tag size="small">{{ c.category }}</el-tag>
            <el-tag size="small" type="info">{{ c.tech_system || '-' }}</el-tag>
            <el-tag size="small" type="warning">{{ c.level || '-' }}</el-tag>
            <el-tag size="small" :type="c.is_free ? 'success' : 'danger'">{{ c.is_free ? '免费' : '¥' + c.price }}</el-tag>
          </div>
          <p class="meta">讲师：{{ c.teacher_name || '-' }} · {{ c.learner_count }} 人在学</p>
          <el-rate :model-value="c.rating" disabled allow-half show-score :score-template="String(c.rating || 0)" />
        </el-card>
      </div>
      <el-empty v-if="!loadingCourses && topCourses.length === 0" description="暂无课程" />
    </section>

    <!-- AI 助手入口带：四项功能直达（未登录时由路由守卫引导登录） -->
    <section class="block">
      <div class="block-head"><h2 class="block-title">AI 学习助手</h2></div>
      <div class="ai-grid">
        <div v-for="a in aiEntries" :key="a.path" class="ai-card" @click="router.push(a.path)">
          <span class="ai-icon"><el-icon :size="22"><component :is="a.icon" /></el-icon></span>
          <span class="ai-name">{{ a.name }}</span>
          <span class="ai-desc">{{ a.desc }}</span>
        </div>
      </div>
    </section>

    <!-- 热门岗位：最新 3 条在招职位 -->
    <section class="block">
      <div class="block-head">
        <h2 class="block-title">热门岗位</h2>
        <el-button text class="more-btn" @click="router.push('/jobs')">查看全部<el-icon class="el-icon--right"><ArrowRight /></el-icon></el-button>
      </div>
      <div v-loading="loadingJobs">
        <el-card v-for="j in hotJobs" :key="j.id" class="job-card" shadow="hover" @click="router.push(`/jobs/${j.id}`)">
          <el-row :gutter="12" align="middle">
            <el-col :xs="24" :sm="16">
              <h3 class="j-title">{{ j.title }} <el-tag size="small" type="info">{{ j.category || '' }}</el-tag></h3>
              <p class="meta">{{ j.company_name }} · {{ j.city || '' }}</p>
            </el-col>
            <el-col :xs="24" :sm="8" class="salary-col">
              <span class="salary">{{ j.salary || '薪资面议' }}</span>
            </el-col>
          </el-row>
        </el-card>
      </div>
      <el-empty v-if="!loadingJobs && hotJobs.length === 0" description="暂无岗位" />
    </section>

    <p class="foot">智课方舟 · 学得会，也找得到方向 · <a class="foot-link" @click="router.push('/official')">看看官网主页 ›</a></p>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { courseApi, jobApi, teachingApi } from '../api'
import { useAuthStore } from '../store/auth'
import { coverFor } from '../utils/covers'

// 路由跳转对象与登录状态
const router = useRouter()
const auth = useAuthStore()
// 顶部搜索框关键词
const keyword = ref('')
// 首页数据：精选课程与在招岗位（全部来自现有接口汇总，不写死）
const topCourses = ref([])
const hotJobs = ref([])
const loadingCourses = ref(true)
const loadingJobs = ref(true)

// 四大入口卡：理论/认证按课程类别筛选，实训按课程类型 kind=practice 筛选，实习就业直达岗位页
const entryCards = [
  { no: '01', name: '理论课程', desc: '打牢基础，建立知识体系', icon: 'Reading', to: { path: '/courses', query: { category: '理论' } } },
  { no: '02', name: '实训课程', desc: '项目驱动，动手做出作品', icon: 'Tools', to: { path: '/courses', query: { kind: 'practice' } } },
  { no: '03', name: '认证课程', desc: '对标岗位能力，拿到认证', icon: 'Medal', to: { path: '/courses', query: { category: '认证' } } },
  { no: '04', name: '实习就业', desc: '真实岗位，投递与 AI 面试', icon: 'Briefcase', to: { path: '/jobs' } }
]

// 学生仪表盘数据：待办清单、全部学习记录与错题（学习记录接口按最近学习倒序，第一条即续学目标）
const isStudent = computed(() => auth.isLoggedIn && auth.user?.role === 'student')
const todos = ref([])
const learningRecords = ref([])
const wrongItems = ref([])
const wrongTotal = ref(0)
const contCourse = computed(() => learningRecords.value[0] || null)
const moreCourses = computed(() => learningRecords.value.slice(1, 4))

// 顶部问候：按本地时段生成问候语，称呼取昵称（无昵称时用用户名）
const displayName = computed(() => auth.user?.nickname || auth.user?.username || '')
const greeting = computed(() => {
  const h = new Date().getHours()
  if (h < 6) return '夜深了'
  if (h < 9) return '早上好'
  if (h < 12) return '上午好'
  if (h < 14) return '中午好'
  if (h < 18) return '下午好'
  return '晚上好'
})
const headSub = computed(() => {
  if (!auth.isLoggedIn) return '课程学习 · 实习就业 · AI 陪练，一站式成长平台'
  if (!isStudent.value) return '课程学习 · 实习就业 · AI 陪练，一站式成长平台'
  return todos.value.length ? `今天有 ${todos.value.length} 件事待处理` : '今天没有待办，保持自己的节奏'
})

// KPI 瓦片：在学课程数/待办数/错题数/平均进度，全部由下方三路接口汇总
const avgProgress = computed(() => {
  if (!learningRecords.value.length) return 0
  const sum = learningRecords.value.reduce((s, r) => s + (r.progress || 0), 0)
  return Math.round(sum / learningRecords.value.length)
})
const kpis = computed(() => [
  { key: 'courses', label: '在学课程', value: learningRecords.value.length, icon: 'Reading', color: '#0071e3', soft: 'rgba(0, 113, 227, 0.1)' },
  { key: 'todos', label: '待办事项', value: todos.value.length, icon: 'List', color: '#e6a23c', soft: 'rgba(230, 162, 60, 0.12)' },
  { key: 'wrong', label: '错题总数', value: wrongTotal.value, icon: 'Notebook', color: '#f56c6c', soft: 'rgba(245, 108, 108, 0.1)' },
  { key: 'progress', label: '整体学习进度', value: avgProgress.value + '%', icon: 'TrendCharts', color: '#67c23a', soft: 'rgba(103, 194, 58, 0.12)' }
])

function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 点待办跳「作业及考试」对应课程与页签（沿用 ?course_id=&tab= 约定）
function goTodo(t) {
  router.push({ path: '/teaching', query: { course_id: t.course_id, tab: t.type === 'assignment' ? 'assign' : 'exam' } })
}

// 拉仪表盘数据：三路独立请求，任一失败只影响对应面板，不整页报错
async function loadWorkbench() {
  if (!isStudent.value) return
  try { const res = await teachingApi.myTodos(); todos.value = res.items || [] } catch { /* ignore */ }
  try { const recs = await courseApi.myLearning(); learningRecords.value = recs || [] } catch { /* ignore */ }
  try {
    const res = await teachingApi.myWrongQuestions()
    wrongItems.value = (res.items || []).slice(0, 3)
    wrongTotal.value = res.total || 0
  } catch { /* ignore */ }
}

// AI 助手四项入口（图标为全局注册的 Element Plus 图标组件名）
const aiEntries = computed(() => [
  { path: '/ai/chat', name: '智能答疑', desc: '有问题随时问', icon: 'ChatDotRound' },
  { path: '/ai/path', name: '学习路径推荐', desc: '按目标排路线', icon: 'Compass' },
  { path: '/ai/report', name: '学习报告', desc: '进度一目了然', icon: 'DataAnalysis' },
  { path: '/ai/interview', name: '数字人 AI 面试', desc: '模拟真实面试', icon: 'VideoCamera' }
])

// 顶部搜索：跳课程广场并把关键词带过去（课程广场挂载时读取）
function goSearch() {
  router.push({ path: '/courses', query: keyword.value ? { keyword: keyword.value } : {} })
}

// 拉取首页数据：精选课程按评分取 4 门；岗位取最新 3 条
async function load() {
  try {
    const res = await courseApi.list({ sort_by: 'rating', page: 1, size: 4 })
    topCourses.value = res.items || []
  } catch { /* 首页局部失败不整页报错 */ } finally { loadingCourses.value = false }
  try {
    const res = await jobApi.list({ page: 1, size: 3 })
    hotJobs.value = res.items || []
  } catch { /* ignore */ } finally { loadingJobs.value = false }
}

onMounted(() => { load(); loadWorkbench() })
</script>

<style scoped>
.home { padding-top: 20px; }
/* 顶部问候行 */
.dash-head {
  display: flex; align-items: center; justify-content: space-between; gap: 20px;
  flex-wrap: wrap; margin-bottom: 16px;
}
.dash-greeting { margin: 0; font-size: 24px; font-weight: 700; color: #1d1d1f; letter-spacing: -0.02em; line-height: 1.25; }
.dash-sub { margin: 4px 0 0; font-size: 13.5px; color: #86868b; }
.dash-search { display: flex; gap: 10px; width: 400px; max-width: 100%; }
.dash-search .el-input { flex: 1; }
.dash-search :deep(.el-input__wrapper) { border-radius: 999px; padding-left: 16px; }
.hero-btn {
  background: #0071e3; color: #fff; border: none; font-weight: 600;
  border-radius: 999px; padding: 0 20px; box-shadow: none;
}
.hero-btn:hover { background: #0077ed; color: #fff; }
/* KPI 数据条 */
.kpi-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 16px; }
.kpi-tile {
  position: relative; background: #fff; border: 1px solid #e3e3e6; border-radius: 16px;
  padding: 14px 16px 14px 20px; display: flex; align-items: center; gap: 12px; overflow: hidden;
}
.kpi-bar { position: absolute; left: 0; top: 0; bottom: 0; width: 4px; }
.kpi-icon {
  width: 40px; height: 40px; border-radius: 11px; flex: none;
  display: flex; align-items: center; justify-content: center;
}
.kpi-text { display: flex; flex-direction: column; }
.kpi-num { font-size: 24px; font-weight: 700; line-height: 1.15; color: #1d1d1f; letter-spacing: -0.01em; }
.kpi-label { font-size: 12.5px; color: #86868b; }
/* 主网格 */
.dash-grid { display: grid; grid-template-columns: minmax(0, 1fr) 350px; gap: 16px; margin-bottom: 42px; align-items: start; }
.dash-col { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
.panel { background: #fff; border: 1px solid #e3e3e6; border-radius: 18px; padding: 16px 18px; }
.panel-head { display: flex; align-items: center; gap: 10px; margin-bottom: 10px; }
.panel-title { margin: 0; font-size: 15px; font-weight: 700; color: #1d1d1f; }
.panel-sub { font-size: 12.5px; color: #86868b; }
.panel-badge {
  margin-left: auto; font-size: 12px; font-weight: 600; color: #0071e3;
  background: rgba(0, 113, 227, 0.08); border-radius: 999px; padding: 2px 10px;
}
.more-btn { color: #0071e3; font-weight: 500; margin-left: auto; padding: 0; }
/* 待办列表（沿用原工作台样式） */
.todo-list { display: flex; flex-direction: column; }
.todo-item {
  display: flex; align-items: center; gap: 8px; padding: 11px 10px; cursor: pointer;
  border-bottom: 1px solid #ececf0; border-radius: 10px; flex-wrap: wrap;
}
.todo-item:last-child { border-bottom: none; }
.todo-item:hover { background: #f5f5f7; }
.todo-item.focus { background: #fff5f5; }
.todo-title { font-weight: 600; color: #1d1d1f; }
.todo-course { color: #86868b; font-size: 13px; }
.todo-deadline { margin-left: auto; color: #6e6e73; font-size: 13px; }
/* 快捷入口小卡 */
.entry-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; }
.entry-mini {
  background: #fbfbfd; border: 1px solid #ececf0; border-radius: 14px; padding: 12px;
  cursor: pointer; display: flex; flex-direction: column; gap: 4px;
  transition: transform 0.22s ease, box-shadow 0.22s ease, background 0.22s ease;
}
.entry-mini:hover { transform: translateY(-2px); box-shadow: 0 10px 22px rgba(0, 0, 0, 0.07); background: #fff; }
.entry-mini-icon {
  width: 34px; height: 34px; border-radius: 9px; color: #fff; background: var(--app-grad);
  display: flex; align-items: center; justify-content: center; margin-bottom: 2px;
}
.entry-mini-name { font-weight: 700; font-size: 14px; color: #1d1d1f; }
.entry-mini-desc { font-size: 12px; color: #86868b; line-height: 1.45; }
/* 继续学习 */
.cont-body { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 8px; }
.cont-cover { width: 100%; height: 110px; object-fit: cover; border-radius: 12px; }
.cont-title { margin: 4px 0 0; font-size: 16px; font-weight: 600; color: #1d1d1f; }
.cont-ring { margin: 4px 0; }
.cont-btn { padding-left: 26px; padding-right: 26px; }
.cont-more { margin-top: 14px; border-top: 1px solid #ececf0; padding-top: 8px; display: flex; flex-direction: column; }
.cont-row { display: flex; align-items: center; gap: 10px; padding: 8px 6px; cursor: pointer; border-radius: 8px; }
.cont-row:hover { background: #f5f5f7; }
.cont-row-name {
  width: 110px; flex: none; font-size: 13px; font-weight: 600; color: #1d1d1f;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.cont-row-bar { flex: 1; }
.cont-row-pct { width: 36px; flex: none; text-align: right; font-size: 12.5px; color: #6e6e73; }
/* 错题本面板 */
.wrong-body { display: flex; flex-direction: column; gap: 10px; }
.wrong-total { display: flex; align-items: baseline; gap: 8px; }
.wrong-num { font-size: 30px; font-weight: 700; line-height: 1.1; color: #f56c6c; letter-spacing: -0.01em; }
.wrong-unit { font-size: 13px; color: #86868b; }
.wrong-list { display: flex; flex-direction: column; }
.wrong-item {
  padding: 9px 8px; cursor: pointer; border-top: 1px solid #ececf0; border-radius: 8px;
  display: flex; flex-direction: column; gap: 2px;
}
.wrong-item:hover { background: #f5f5f7; }
.wrong-q {
  font-size: 13.5px; font-weight: 600; color: #1d1d1f; line-height: 1.45;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden;
}
.wrong-from { font-size: 12px; color: #86868b; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.wrong-none { margin: 0; font-size: 13px; color: #86868b; }
/* 下方通用区块（精选课程 / AI 助手 / 热门岗位，样式沿用原首页） */
.block { margin-bottom: 42px; }
.block-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.block-title { margin: 0; font-size: 27px; font-weight: 700; color: #1d1d1f; letter-spacing: -0.02em; }
.course-card { cursor: pointer; transition: transform 0.22s ease; }
.course-card:hover { transform: translateY(-4px); }
.cover { height: 140px; border-radius: 18px; background: linear-gradient(120deg, #0071e3 0%, #0090ff 52%, #64d2ff 100%); color: #fff; display: flex; align-items: center; justify-content: center; font-size: 34px; font-weight: 700; letter-spacing: 4px; margin-bottom: 12px; box-shadow: none; }
.cover-img { width: 100%; height: 140px; object-fit: cover; border-radius: 18px; margin-bottom: 12px; display: block; }
.c-title { margin: 0 0 8px; font-size: 16px; font-weight: 600; color: #1d1d1f; }
.tags { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }
.meta { color: #86868b; font-size: 13px; margin: 0 0 6px; }
.ai-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 14px; }
.ai-card {
  background: #fff; border: 1px solid #e3e3e6; border-radius: 18px;
  padding: 16px; cursor: pointer; display: flex; flex-direction: column; gap: 5px;
  transition: transform 0.22s ease, box-shadow 0.22s ease;
}
.ai-card:hover { transform: translateY(-3px); box-shadow: 0 12px 26px rgba(0, 0, 0, 0.08); }
.ai-icon {
  width: 42px; height: 42px; border-radius: 11px; color: #fff;
  display: flex; align-items: center; justify-content: center;
  background: #0071e3;
  box-shadow: none;
  margin-bottom: 4px;
}
.ai-name { font-weight: 700; color: #1d1d1f; }
.ai-desc { font-size: 12.5px; color: #86868b; }
.job-card { cursor: pointer; margin-bottom: 12px; transition: transform 0.22s ease; }
.job-card:hover { transform: translateY(-3px); }
.j-title { margin: 0 0 6px; font-size: 16px; font-weight: 600; color: #1f2430; }
.salary { color: #f56c6c; font-weight: 700; }
.salary-col { text-align: right; }
.foot { text-align: center; color: #9aa1b5; font-size: 13px; margin: 6px 0 10px; }
.foot-link { color: #0066cc; cursor: pointer; }
.foot-link:hover { text-decoration: underline; }
/* 响应式：窄屏主网格与 KPI 自动降列 */
@media (max-width: 1080px) {
  .entry-row { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 960px) {
  .dash-grid { grid-template-columns: 1fr; }
  .kpi-row { grid-template-columns: repeat(2, 1fr); }
}
@media (max-width: 640px) {
  .salary-col { text-align: left; margin-top: 6px; }
  .dash-search { width: 100%; }
  .dash-greeting { font-size: 20px; }
  .entry-row { grid-template-columns: 1fr; }
}
</style>
