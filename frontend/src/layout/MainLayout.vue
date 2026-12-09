<!-- 页面用途：全站主布局，Apple 式顶部毛玻璃导航栏（品牌 + 横向导航 + 通知/用户区）承载各业务页面的路由出口（2026-12-07 布局重构：左侧栏改顶部导航） -->
<template>
  <div class="layout">
    <header class="topbar">
      <div class="bar-in">
        <div class="brand" @click="router.push('/')">
          <span class="brand-badge"><el-icon :size="15"><Reading /></el-icon></span>
          <span class="brand-text">智课方舟</span>
        </div>
        <el-menu :default-active="active" class="top-nav" mode="horizontal" router :ellipsis="false">
          <el-menu-item index="/courses"><span>课程广场</span></el-menu-item>
          <el-menu-item index="/jobs"><span>实习就业</span></el-menu-item>
          <el-menu-item index="/community"><span>学习社区</span></el-menu-item>
          <el-menu-item v-if="auth.isLoggedIn" index="/my/learning"><span>我的学习</span></el-menu-item>
          <el-menu-item v-if="auth.isLoggedIn" index="/my/applications"><span>我的申请</span></el-menu-item>
          <el-menu-item v-if="auth.isLoggedIn" index="/teaching"><span>作业及考试</span></el-menu-item>
          <el-menu-item v-if="auth.canManage" index="/teacher/todos"><span>教学待办</span></el-menu-item>
          <el-menu-item v-if="auth.isLoggedIn && auth.user?.role === 'student'" index="/my/wrong-book"><span>错题本</span></el-menu-item>
          <el-sub-menu index="ai">
            <template #title><span>AI 学习助手</span></template>
            <el-menu-item index="/ai/chat">智能答疑</el-menu-item>
            <el-menu-item index="/ai/path">学习路径推荐</el-menu-item>
            <el-menu-item index="/ai/workshop">AI 编程工坊</el-menu-item>
            <el-menu-item index="/ai/report">学习报告</el-menu-item>
            <el-menu-item index="/ai/interview">数字人 AI 面试</el-menu-item>
          </el-sub-menu>
          <el-menu-item v-if="auth.canManage" index="/admin"><span>后台管理</span></el-menu-item>
          <el-menu-item v-if="auth.isAdmin" index="/admin/teacher-applications"><span>教师申请</span></el-menu-item>
        </el-menu>
        <div class="bar-actions">
          <ThemeToggle />
          <el-dropdown v-if="auth.isLoggedIn" trigger="click" @command="onNotifCommand" class="bell-box">
            <el-badge :value="unread" :hidden="unread === 0" type="danger" class="bell-badge">
              <span class="icon-btn"><el-icon :size="19"><Bell /></el-icon></span>
            </el-badge>
            <template #dropdown>
              <el-dropdown-menu class="notif-menu">
                <el-dropdown-item v-if="recent.length === 0" disabled>暂无通知</el-dropdown-item>
                <el-dropdown-item v-for="n in recent" :key="n.id" :command="n.id" class="notif-item">
                  <span :class="{ 'n-unread': !n.is_read }">{{ n.title }}</span>
                </el-dropdown-item>
                <el-dropdown-item command="all" divided class="notif-all">查看全部通知</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
          <template v-if="auth.isLoggedIn">
            <el-dropdown @command="onCommand" class="user-drop">
              <span class="user-info">
                <el-avatar :size="30" :src="auth.user?.avatar_url || undefined">{{ (auth.user?.nickname || auth.user?.username || '?').slice(0, 1) }}</el-avatar>
                <span class="nickname">{{ auth.user?.nickname || auth.user?.username }}</span>
              </span>
              <template #dropdown>
                <el-dropdown-menu>
                  <el-dropdown-item command="profile">个人中心</el-dropdown-item>
                  <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
                </el-dropdown-menu>
              </template>
            </el-dropdown>
          </template>
          <el-button v-else type="primary" class="login-btn" @click="router.push('/login')">登录 / 注册</el-button>
        </div>
      </div>
    </header>
    <main class="main">
      <router-view />
    </main>
    <!-- 小艾伴学全局挂载：登录/官网为布局外独立路由天然不显示；布局内按路由
         meta.hideCompanion 名单隐藏（考试作答页、后台管理、智能答疑专页） -->
    <AiCompanion v-if="!route.meta.hideCompanion" :course-id="companionCourseId" />
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../store/auth'
import { notificationApi } from '../api'
import AiCompanion from '../components/AiCompanion.vue'
import ThemeToggle from '../components/ThemeToggle.vue'

// 当前路由、路由跳转对象与登录状态仓库
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

// 小艾课程上下文推导：课程详情页取路径 id；实训页取路径 courseId；
// 作业及考试等页取 ?course_id= 查询参数；都拿不到时为 null 走通用模式
const companionCourseId = computed(() => {
  if (route.name === 'course-detail') return Number(route.params.id) || null
  if (route.name === 'practice') return Number(route.params.courseId) || null
  const q = Number(route.query.course_id)
  return q > 0 ? q : null
})

// 通知铃铛：登录后拉取未读数与最近通知，路由变化时刷新角标
const unread = ref(0)
const recent = ref([])

// 拉取通知列表第一页，用于刷新铃铛未读数角标和下拉中的最近通知；未登录时清空
async function loadNotifs() {
  if (!auth.isLoggedIn) { unread.value = 0; recent.value = []; return }
  try {
    const res = await notificationApi.list({ page: 1, size: 8 })
    unread.value = res.unread_count
    recent.value = res.items
  } catch { /* 角标刷新失败不打断页面 */ }
}

// 路由变化时刷新通知角标（immediate 保证首次进入也立即拉一次），登录状态变化时同样刷新
watch(() => route.path, loadNotifs, { immediate: true })
watch(() => auth.isLoggedIn, loadNotifs)

// 处理通知下拉点击：选“查看全部”直接进通知页；点某条未读通知先标已读并扣减角标，再进通知页
async function onNotifCommand(cmd) {
  if (cmd === 'all') { router.push('/notifications'); return }
  const n = recent.value.find((x) => x.id === cmd)
  if (n && !n.is_read) {
    try { await notificationApi.read(n.id); n.is_read = true; unread.value = Math.max(0, unread.value - 1) } catch { /* ignore */ }
  }
  router.push('/notifications')
}

// 计算顶部导航的高亮项：课程/职位详情页归到各自列表项，AI 子页面统一高亮 AI 菜单，其余按当前路径
const active = computed(() => {
  if (route.path.startsWith('/courses')) return '/courses'
  if (route.path.startsWith('/jobs')) return '/jobs'
  if (route.path.startsWith('/ai')) return 'ai'
  return route.path
})

// 处理用户头像下拉命令：进入个人中心，或退出登录后跳回登录页
function onCommand(cmd) {
  if (cmd === 'profile') router.push('/profile')
  if (cmd === 'logout') {
    auth.logout()
    router.push('/login')
  }
}
</script>

<style scoped>
.layout { min-height: 100vh; }

/* 顶部毛玻璃导航栏（Apple 式）：半透明白 + 背景模糊 + 发丝线下边框，整站粘性置顶 */
.topbar {
  position: sticky;
  top: 0;
  z-index: 200;
  background: var(--app-topbar);
  backdrop-filter: saturate(180%) blur(20px);
  -webkit-backdrop-filter: saturate(180%) blur(20px);
  border-bottom: 1px solid var(--app-border);
}
.bar-in {
  max-width: 1240px;
  margin: 0 auto;
  padding: 0 20px;
  height: 52px;
  display: flex;
  align-items: center;
  gap: 18px;
}
.brand {
  display: flex; align-items: center; gap: 8px;
  cursor: pointer; flex: none;
}
.brand-badge {
  width: 28px; height: 28px; border-radius: 8px; flex: none;
  display: flex; align-items: center; justify-content: center;
  color: #fff; background: #0071e3;
}
.brand-text { font-size: 17px; font-weight: 700; color: var(--app-text); letter-spacing: -0.01em; white-space: nowrap; }

/* 横向导航：纯文字、无边框，当前项蓝字加粗 */
.top-nav {
  flex: 1;
  border-bottom: none;
  background: transparent;
  height: 52px;
  min-width: 0;
}
.top-nav .el-menu-item,
.top-nav .el-sub-menu__title {
  height: 52px;
  line-height: 52px;
  padding: 0 11px;
  font-size: 14px;
  color: var(--app-text-2);
  border-bottom: none;
}
.top-nav .el-menu-item:hover,
.top-nav .el-sub-menu__title:hover { background: transparent; color: #0071e3; }
.top-nav .el-menu-item.is-active {
  color: #0071e3;
  font-weight: 600;
  border-bottom: none;
  background: transparent;
}
.top-nav .el-sub-menu.is-active .el-sub-menu__title { color: #0071e3; font-weight: 600; border-bottom: none; }

.bar-actions { display: flex; align-items: center; gap: 14px; flex: none; }
.icon-btn {
  display: inline-flex; align-items: center; justify-content: center;
  width: 34px; height: 34px; border-radius: 999px;
  color: var(--app-text-2); cursor: pointer;
  transition: background 0.2s;
}
.icon-btn:hover { background: var(--app-hover); color: #0071e3; }
.bell-badge { cursor: pointer; }
.user-info {
  display: flex; align-items: center; gap: 8px; cursor: pointer;
  padding: 4px 6px; border-radius: 999px;
  transition: background 0.2s;
}
.user-info:hover { background: var(--app-hover); }
.nickname { max-width: 96px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; font-size: 14px; color: var(--app-text); }
.login-btn { flex: none; }
.n-unread { font-weight: 700; color: var(--app-text); }
.notif-all { text-align: center; color: #0071e3; }
.main { padding: 0; min-width: 0; }

/* 小屏：导航换行成第二行横向滚动，品牌与操作区保持第一行 */
@media (max-width: 900px) {
  .bar-in { flex-wrap: wrap; height: auto; padding: 8px 12px 0; row-gap: 2px; }
  .top-nav {
    order: 3;
    flex: 1 1 100%;
    height: 44px;
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-width: none;
  }
  .top-nav::-webkit-scrollbar { display: none; }
  .top-nav .el-menu-item, .top-nav .el-sub-menu { flex: none; white-space: nowrap; }
  .top-nav .el-menu-item, .top-nav .el-sub-menu__title { height: 44px; line-height: 44px; }
  .bar-actions { margin-left: auto; }
  .nickname { display: none; }
}
</style>
