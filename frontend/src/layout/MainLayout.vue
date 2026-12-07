<!-- 页面用途：全站主布局，左侧边栏（品牌 + 纵向导航 + 通知/用户区）承载各业务页面的路由出口（2026-12-04 美化：顶栏改左侧 dock 栏） -->
<template>
  <el-container class="layout">
    <el-aside class="sidebar" width="232px">
      <div class="brand" @click="router.push('/')">
        <span class="brand-badge"><el-icon :size="20"><Reading /></el-icon></span>
        <span class="brand-meta">
          <span class="brand-text">智慧教育平台</span>
          <span class="brand-sub">Edu AI Platform</span>
        </span>
      </div>
      <el-menu :default-active="active" class="side-nav" router :ellipsis="false">
        <el-menu-item index="/courses"><el-icon><Notebook /></el-icon><span>课程广场</span></el-menu-item>
        <el-menu-item index="/jobs"><el-icon><Briefcase /></el-icon><span>实习就业</span></el-menu-item>
        <el-menu-item index="/community"><el-icon><ChatLineRound /></el-icon><span>学习社区</span></el-menu-item>
        <el-menu-item v-if="auth.isLoggedIn" index="/my/learning"><el-icon><Reading /></el-icon><span>我的学习</span></el-menu-item>
        <el-menu-item v-if="auth.isLoggedIn" index="/my/applications"><el-icon><Document /></el-icon><span>我的申请</span></el-menu-item>
        <el-menu-item v-if="auth.isLoggedIn" index="/teaching"><el-icon><EditPen /></el-icon><span>作业及考试</span></el-menu-item>
        <el-sub-menu index="ai">
          <template #title><el-icon><MagicStick /></el-icon><span>AI 学习助手</span></template>
          <el-menu-item index="/ai/chat">智能答疑</el-menu-item>
          <el-menu-item index="/ai/path">学习路径推荐</el-menu-item>
          <el-menu-item v-if="!auth.canManage" index="/ai/grade">作业自动批改</el-menu-item>
          <el-menu-item v-if="auth.canManage" index="/ai/grade">批改记录</el-menu-item>
          <el-menu-item index="/ai/workshop">AI 编程工坊</el-menu-item>
          <el-menu-item index="/ai/report">学习报告</el-menu-item>
          <el-menu-item index="/ai/interview">数字人 AI 面试</el-menu-item>
        </el-sub-menu>
        <el-menu-item v-if="auth.canManage" index="/admin"><el-icon><Setting /></el-icon><span>后台管理</span></el-menu-item>
        <el-menu-item v-if="auth.isAdmin" index="/admin/teacher-applications"><el-icon><Stamp /></el-icon><span>教师申请</span></el-menu-item>
      </el-menu>
      <div class="side-footer">
        <el-dropdown v-if="auth.isLoggedIn" trigger="click" @command="onNotifCommand" class="bell-box">
          <el-badge :value="unread" :hidden="unread === 0" type="danger" class="bell-badge">
            <span class="bell-chip"><el-icon :size="18"><Bell /></el-icon><span class="bell-label">通知</span></span>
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
        <div class="user-box">
          <template v-if="auth.isLoggedIn">
            <el-dropdown @command="onCommand" class="user-drop">
              <span class="user-info">
                <el-avatar :size="32" :src="auth.user?.avatar_url || undefined">{{ (auth.user?.nickname || auth.user?.username || '?').slice(0, 1) }}</el-avatar>
                <span class="user-meta">
                  <span class="nickname">{{ auth.user?.nickname || auth.user?.username }}</span>
                  <el-tag size="small" :type="auth.isAdmin ? 'danger' : auth.isTeacher ? 'warning' : 'success'">{{ auth.roleName }}</el-tag>
                </span>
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
    </el-aside>
    <el-main class="main">
      <router-view />
    </el-main>
  </el-container>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../store/auth'
import { notificationApi } from '../api'

// 当前路由、路由跳转对象与登录状态仓库
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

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

// 计算侧边导航的高亮项：课程/职位详情页归到各自列表项，AI 子页面统一高亮 AI 菜单，其余按当前路径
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

/* 左侧 dock 栏：白底、细边、轻阴影，整列粘性固定，内部纵向滚动 */
.sidebar {
  background: #fff;
  border-right: 1px solid #e8eaf3;
  box-shadow: 2px 0 14px rgba(31, 38, 135, 0.05);
  display: flex;
  flex-direction: column;
  position: sticky;
  top: 0;
  height: 100vh;
  overflow: hidden;
}
.brand {
  display: flex; align-items: center; gap: 10px;
  padding: 18px 18px 14px;
  cursor: pointer;
}
.brand-badge {
  width: 38px; height: 38px; border-radius: 11px; flex: none;
  display: flex; align-items: center; justify-content: center;
  color: #fff;
  background: linear-gradient(135deg, #4f46e5 0%, #06b6d4 100%);
  box-shadow: 0 6px 14px rgba(79, 70, 229, 0.35);
}
.brand-meta { display: flex; flex-direction: column; line-height: 1.25; min-width: 0; }
.brand-text { font-size: 16.5px; font-weight: 700; color: #1f2430; white-space: nowrap; }
.brand-sub { font-size: 11px; color: #9aa1b5; letter-spacing: 0.4px; white-space: nowrap; }

.side-nav { border-right: none; flex: 1; overflow-y: auto; padding: 6px 12px; }
.side-nav .el-menu-item,
.side-nav .el-sub-menu__title {
  border-radius: 10px;
  margin-bottom: 4px;
  height: 44px;
  line-height: 44px;
  color: #454c5f;
}
.side-nav .el-menu-item:hover,
.side-nav .el-sub-menu__title:hover { background: #f0f1fe; color: #4f46e5; }
.side-nav .el-menu-item.is-active {
  background: linear-gradient(90deg, #4f46e5, #6366f1);
  color: #fff;
  font-weight: 600;
  box-shadow: 0 6px 14px rgba(79, 70, 229, 0.28);
}
.side-nav .el-sub-menu .el-menu-item { height: 40px; line-height: 40px; }

.side-footer {
  border-top: 1px solid #eef0f6;
  padding: 12px 14px 14px;
  display: flex; flex-direction: column; gap: 10px;
}
.bell-box { align-self: flex-start; }
.bell-badge { cursor: pointer; }
.bell-chip {
  display: inline-flex; align-items: center; gap: 7px;
  padding: 6px 12px; border-radius: 999px;
  background: #f4f5fb; color: #454c5f; font-size: 13px;
  transition: background 0.2s;
}
.bell-chip:hover { background: #e9ebfd; color: #4f46e5; }
.user-box { width: 100%; }
.user-drop { width: 100%; }
.user-info {
  display: flex; align-items: center; gap: 10px; cursor: pointer;
  padding: 8px 10px; border-radius: 12px; background: #f8f9fd;
  transition: background 0.2s;
}
.user-info:hover { background: #eef0fe; }
.user-meta { display: flex; align-items: center; gap: 8px; min-width: 0; }
.nickname { max-width: 96px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 600; color: #1f2430; }
.login-btn { width: 100%; }
.n-unread { font-weight: 700; color: #303133; }
.notif-all { text-align: center; color: #4f46e5; }
.main { padding: 0; min-width: 0; }

/* 小屏：侧栏收成顶部条（品牌一行 + 菜单横向滚动 + 底部区横排），不遮挡内容 */
@media (max-width: 820px) {
  .layout { flex-direction: column; }
  .sidebar {
    width: 100% !important;
    height: auto;
    position: static;
    flex-direction: row;
    flex-wrap: wrap;
    align-items: center;
    border-right: none;
    border-bottom: 1px solid #e8eaf3;
    overflow: visible;
  }
  .brand { padding: 10px 12px; }
  .brand-sub { display: none; }
  .brand-text { font-size: 15px; }
  .side-nav {
    order: 3;
    flex: 1 1 100%;
    display: flex;
    overflow-x: auto; overflow-y: hidden;
    padding: 4px 8px 8px;
    scrollbar-width: none;
  }
  .side-nav::-webkit-scrollbar { display: none; }
  .side-nav .el-menu-item, .side-nav .el-sub-menu { flex: none; white-space: nowrap; }
  .side-nav .el-menu-item, .side-nav .el-sub-menu__title { height: 38px; line-height: 38px; margin-bottom: 0; }
  .side-footer {
    margin-left: auto;
    border-top: none;
    flex-direction: row;
    align-items: center;
    padding: 8px 10px;
  }
  .user-info { padding: 4px 6px; background: transparent; }
  .nickname { display: none; }
  .bell-label { display: none; }
  .bell-chip { padding: 6px 8px; }
}
</style>
<style>
/* 通知下拉宽度在小屏下收敛，避免溢出 */
.notif-menu { max-width: min(360px, 92vw); }
.notif-menu .notif-item .el-dropdown-menu__item, .notif-item { white-space: normal; line-height: 1.5; }
</style>
