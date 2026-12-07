<!-- 页面用途：平台首页（2026-12-04 新增）：Hero 搜索 + 实时数据条 + 精选课程 + 热门岗位 + AI 助手入口，数据全部来自现有课程/岗位接口 -->
<template>
  <div class="page home">
    <!-- Hero：品牌横幅 + 课程搜索（提交后跳课程广场并带上关键词） -->
    <section class="hero">
      <h1 class="hero-title">智课方舟</h1>
      <p class="hero-sub">课程学习 · 实习就业 · AI 陪练，一站式成长平台</p>
      <div class="hero-search">
        <el-input v-model="keyword" placeholder="搜课程名 / 讲师名" size="large" clearable
          @keyup.enter="goSearch">
          <template #prefix><el-icon><Search /></el-icon></template>
        </el-input>
        <el-button size="large" class="hero-btn" @click="goSearch">搜索课程</el-button>
      </div>
      <div class="hero-stats">
        <div class="stat"><span class="stat-num">{{ stats.courses }}</span><span class="stat-label">门在架课程</span></div>
        <div class="stat"><span class="stat-num">{{ stats.learners }}</span><span class="stat-label">人次在学</span></div>
        <div class="stat"><span class="stat-num">{{ stats.jobs }}</span><span class="stat-label">个在招岗位</span></div>
        <div class="stat"><span class="stat-num">4</span><span class="stat-label">项 AI 助手功能</span></div>
      <p class="official-link"><a @click="router.push('/official')">看看官网主页 ›</a></p>
    </div>
    </section>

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

    <p class="foot">智课方舟 · 学得会，也找得到方向</p>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { courseApi, jobApi } from '../api'
import { useAuthStore } from '../store/auth'
import { coverFor } from '../utils/covers'

// 路由跳转对象与登录状态（批改入口文案按角色区分：学生是自查工具，教师/管理员是记录查看）
const router = useRouter()
const auth = useAuthStore()
// Hero 搜索框关键词
const keyword = ref('')
// 首页数据：精选课程、在招岗位与统计条（全部来自现有接口汇总，不写死）
const topCourses = ref([])
const hotJobs = ref([])
const loadingCourses = ref(true)
const loadingJobs = ref(true)
const stats = reactive({ courses: 0, learners: 0, jobs: 0 })

// AI 助手四项入口（图标为全局注册的 Element Plus 图标组件名；批改入口按角色换名）
const aiEntries = computed(() => [
  { path: '/ai/chat', name: '智能答疑', desc: '有问题随时问', icon: 'ChatDotRound' },
  { path: '/ai/path', name: '学习路径推荐', desc: '按目标排路线', icon: 'Compass' },
  { path: '/ai/report', name: '学习报告', desc: '进度一目了然', icon: 'DataAnalysis' },
  { path: '/ai/interview', name: '数字人 AI 面试', desc: '模拟真实面试', icon: 'VideoCamera' }
])

// Hero 搜索：跳课程广场并把关键词带过去（课程广场挂载时读取）
function goSearch() {
  router.push({ path: '/courses', query: keyword.value ? { keyword: keyword.value } : {} })
}

// 拉取首页数据：精选课程按评分取 4 门；统计条用全量课程汇总在学人次；岗位取最新 3 条与总数
async function load() {
  try {
    const res = await courseApi.list({ sort_by: 'rating', page: 1, size: 4 })
    topCourses.value = res.items || []
    stats.courses = res.total || 0
  } catch { /* 首页局部失败不整页报错 */ } finally { loadingCourses.value = false }
  try {
    const all = await courseApi.list({ page: 1, size: 100 })
    stats.learners = (all.items || []).reduce((s, c) => s + (c.learner_count || 0), 0)
  } catch { /* ignore */ }
  try {
    const res = await jobApi.list({ page: 1, size: 3 })
    hotJobs.value = res.items || []
    stats.jobs = res.total || 0
  } catch { /* ignore */ } finally { loadingJobs.value = false }
}

onMounted(load)
</script>

<style scoped>
.home { padding-top: 20px; }
.hero {
  border-radius: 28px;
  padding: 76px 40px 56px;
  color: #1d1d1f;
  background: #fff;
  border: 1px solid #e3e3e6;
  box-shadow: none;
  margin-bottom: 34px;
  text-align: center;
}
.hero-title { margin: 0 0 14px; font-size: 54px; font-weight: 700; letter-spacing: -0.025em; line-height: 1.08; }
.hero-sub { margin: 0 auto 30px; font-size: 18px; color: #6e6e73; opacity: 1; max-width: 640px; line-height: 1.5; }
.hero-search { display: flex; gap: 10px; max-width: 560px; margin: 0 auto; }
.hero-search :deep(.el-input__wrapper) { border-radius: 999px; padding-left: 18px; }
.hero-search .el-input { flex: 1; }
.hero-btn {
  background: #0071e3; color: #fff; border: none; font-weight: 600;
  border-radius: 999px; padding: 0 24px; box-shadow: none;
}
.hero-btn:hover { background: #0077ed; color: #fff; }
.hero-stats { display: flex; gap: 56px; margin-top: 40px; flex-wrap: wrap; justify-content: center; }
.stat { display: flex; flex-direction: column; align-items: center; }
.stat-num { font-size: 28px; font-weight: 700; line-height: 1.15; color: #1d1d1f; letter-spacing: -0.01em; }
.stat-label { font-size: 12.5px; color: #86868b; opacity: 1; }
.official-link { margin-top: 26px; }
.official-link a { color: #0066cc; font-size: 14.5px; cursor: pointer; }
.official-link a:hover { text-decoration: underline; }
.block { margin-bottom: 42px; }
.block-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.block-title { margin: 0; font-size: 27px; font-weight: 700; color: #1d1d1f; letter-spacing: -0.02em; }
.more-btn { color: #0071e3; font-weight: 500; }
.course-card { cursor: pointer; transition: transform 0.22s ease; }
.course-card:hover { transform: translateY(-4px); }
.cover { height: 140px; border-radius: 18px; background: linear-gradient(120deg, #0071e3 0%, #0090ff 52%, #64d2ff 100%); color: #fff; display: flex; align-items: center; justify-content: center; font-size: 34px; font-weight: 700; letter-spacing: 4px; margin-bottom: 12px; box-shadow: none; border-radius: 18px; }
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
@media (max-width: 640px) {
  .salary-col { text-align: left; margin-top: 6px; }
  .hero { padding: 28px 18px 22px; }
  .hero-title { font-size: 27px; }
  .hero-stats { gap: 22px; }
}
.foot { text-align: center; color: #9aa1b5; font-size: 13px; margin: 6px 0 10px; }
</style>
