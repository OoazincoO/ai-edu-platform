<!-- 页面用途：全站主布局，提供顶部品牌与导航、通知铃铛、用户菜单，并承载各业务页面的路由出口 -->
<template>
  <el-container class="layout">
    <el-header class="header">
      <div class="brand" @click="router.push('/courses')">
        <el-icon :size="22"><Reading /></el-icon>
        <span class="brand-text">智慧教育平台</span>
      </div>
      <el-menu mode="horizontal" :default-active="active" class="nav" router :ellipsis="false">
        <el-menu-item index="/courses">课程广场</el-menu-item>
        <el-menu-item index="/jobs">实习就业</el-menu-item>
        <el-menu-item index="/community">学习社区</el-menu-item>
        <el-menu-item v-if="auth.isLoggedIn" index="/my/learning">我的学习</el-menu-item>
        <el-menu-item v-if="auth.isLoggedIn" index="/my/applications">我的申请</el-menu-item>
        <el-sub-menu index="ai">
          <template #title>AI 学习助手</template>
          <el-menu-item index="/ai/chat">智能答疑</el-menu-item>
          <el-menu-item index="/ai/path">学习路径推荐</el-menu-item>
          <el-menu-item index="/ai/grade">作业自动批改</el-menu-item>
          <el-menu-item index="/ai/report">学习报告</el-menu-item>
          <el-menu-item index="/ai/interview">数字人 AI 面试</el-menu-item>
        </el-sub-menu>
        <el-menu-item v-if="auth.canManage" index="/admin">后台管理</el-menu-item>
        <el-menu-item v-if="auth.isAdmin" index="/admin/teacher-applications">教师申请</el-menu-item>
      </el-menu>
      <el-dropdown v-if="auth.isLoggedIn" trigger="click" @command="onNotifCommand" class="bell-box">
        <el-badge :value="unread" :hidden="unread === 0" type="danger" class="bell-badge">
          <el-icon :size="20" class="bell"><Bell /></el-icon>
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
          <el-dropdown @command="onCommand">
            <span class="user-info">
              <el-avatar :size="30" :src="auth.user?.avatar_url || undefined">{{ (auth.user?.nickname || auth.user?.username || '?').slice(0, 1) }}</el-avatar>
              <span class="nickname">{{ auth.user?.nickname || auth.user?.username }}</span>
              <el-tag size="small" :type="auth.isAdmin ? 'danger' : auth.isTeacher ? 'warning' : 'success'">{{ auth.roleName }}</el-tag>
            </span>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item command="profile">个人中心</el-dropdown-item>
                <el-dropdown-item command="logout" divided>退出登录</el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </template>
        <el-button v-else type="primary" @click="router.push('/login')">登录 / 注册</el-button>
      </div>
    </el-header>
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
.header { display: flex; align-items: center; gap: 12px; background: #fff; border-bottom: 1px solid #e4e7ed; padding: 0 16px; flex-wrap: wrap; height: auto; min-height: 60px; }
.brand { display: flex; align-items: center; gap: 8px; cursor: pointer; color: #409eff; font-weight: 700; white-space: nowrap; }
.brand-text { font-size: 17px; color: #303133; }
.nav { flex: 1; border-bottom: none; min-width: 0; }
.user-box { margin-left: auto; }
.user-info { display: flex; align-items: center; gap: 8px; cursor: pointer; }
.nickname { max-width: 120px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.main { padding: 0; }
.bell-box { flex: none; }
.bell-badge { cursor: pointer; display: flex; align-items: center; }
.bell { color: #606266; }
.n-unread { font-weight: 700; color: #303133; }
.notif-all { text-align: center; color: #409eff; }
@media (max-width: 640px) {
  .header { padding: 6px 10px; }
  .brand-text { font-size: 15px; }
  .nickname { display: none; }
  /* 375px 下导航改为可横向滚动的单行，不再折行挤压 */
  .nav { overflow-x: auto; overflow-y: hidden; scrollbar-width: none; }
  .nav::-webkit-scrollbar { display: none; }
  .nav .el-menu-item, .nav .el-sub-menu { flex: none; white-space: nowrap; }
}
</style>
<style>
/* 通知下拉宽度在小屏下收敛，避免溢出 */
.notif-menu { max-width: min(360px, 92vw); }
.notif-menu .notif-item .el-dropdown-menu__item, .notif-item { white-space: normal; line-height: 1.5; }
</style>
