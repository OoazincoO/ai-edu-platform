// 文件用途：定义全站路由表与全局前置守卫，负责页面跳转、未登录拦截和后台管理权限拦截
import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../store/auth'

// 路由表：登录页独立展示，其余页面嵌套在主布局下；meta.public 表示免登录可访问，meta.manageOnly 表示仅管理员/教师可访问
const routes = [
  { path: '/login', name: 'login', component: () => import('../views/Login.vue'), meta: { public: true, title: '登录/注册' } },
  { path: '/reset-password', name: 'reset-password', component: () => import('../views/ResetPassword.vue'), meta: { public: true, title: '找回密码' } },
  { path: '/official', name: 'official', component: () => import('../views/Official.vue'), meta: { public: true, title: '智课方舟官网' } },
  {
    path: '/',
    component: () => import('../layout/MainLayout.vue'),
    children: [
      { path: '', name: 'home', component: () => import('../views/Home.vue'), meta: { public: true, title: '首页' } },
      { path: 'courses', name: 'courses', component: () => import('../views/Courses.vue'), meta: { public: true, title: '课程广场' } },
      { path: 'courses/:id', name: 'course-detail', component: () => import('../views/CourseDetail.vue'), meta: { public: true, title: '课程详情' } },
      { path: 'my/learning', name: 'my-learning', component: () => import('../views/MyLearning.vue'), meta: { title: '我的学习' } },
      { path: 'my/wrong-book', name: 'wrong-book', component: () => import('../views/WrongBook.vue'), meta: { title: '错题本' } },
      { path: 'jobs', name: 'jobs', component: () => import('../views/Jobs.vue'), meta: { public: true, title: '实习就业' } },
      { path: 'jobs/:id', name: 'job-detail', component: () => import('../views/JobDetail.vue'), meta: { public: true, title: '职位详情' } },
      { path: 'my/applications', name: 'my-applications', component: () => import('../views/MyApplications.vue'), meta: { title: '我的申请' } },
      { path: 'profile', name: 'profile', component: () => import('../views/Profile.vue'), meta: { title: '个人中心' } },
      { path: 'admin', name: 'admin', component: () => import('../views/Admin.vue'), meta: { title: '后台管理', manageOnly: true, hideCompanion: true } },
      { path: 'admin/teacher-applications', name: 'teacher-applications', component: () => import('../views/TeacherApplications.vue'), meta: { title: '教师申请', adminOnly: true, hideCompanion: true } },
      { path: 'ai/chat', name: 'ai-chat', component: () => import('../views/AiChat.vue'), meta: { title: '智能答疑', hideCompanion: true } },
      { path: 'ai/path', name: 'ai-path', component: () => import('../views/AiPath.vue'), meta: { title: '学习路径推荐' } },
      { path: 'ai/workshop', name: 'ai-workshop', component: () => import('../views/AiWorkshop.vue'), meta: { title: 'AI 编程工坊' } },
      { path: 'ai/report', name: 'ai-report', component: () => import('../views/AiReport.vue'), meta: { title: '学习报告' } },
      { path: 'ai/interview', name: 'ai-interview', component: () => import('../views/AiInterview.vue'), meta: { title: '数字人 AI 面试' } },
      { path: 'notifications', name: 'notifications', component: () => import('../views/Notifications.vue'), meta: { title: '学习提醒' } },
      { path: 'teaching', name: 'teaching', component: () => import('../views/Teaching.vue'), meta: { title: '作业及考试' } },
      { path: 'teacher/todos', name: 'teacher-todos', component: () => import('../views/TeacherTodos.vue'), meta: { title: '教学待办', manageOnly: true } },
      { path: 'practice/:courseId', name: 'practice', component: () => import('../views/Practice.vue'), meta: { title: '实训流程' } },
      { path: 'teaching/exam/:id', name: 'exam-take', component: () => import('../views/ExamTake.vue'), meta: { title: '参加考试', hideCompanion: true } },
      { path: 'community', name: 'community', component: () => import('../views/Community.vue'), meta: { public: true, title: '学习社区' } },
      { path: 'community/:id', name: 'community-post', component: () => import('../views/CommunityPost.vue'), meta: { public: true, title: '帖子详情' } }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

// 创建使用 HTML5 History 模式的路由实例
const router = createRouter({
  history: createWebHistory(),
  routes
})

// 全局前置守卫：每次跳转前统一校验登录态与管理权限
// 为什么放在守卫里：避免每个页面重复写拦截逻辑，也防止用户直接输入地址绕过页面内的入口限制
router.beforeEach((to) => {
  // 读取当前登录状态
  const auth = useAuthStore()
  // 非公开页面未登录时跳到登录页，并带上原目标地址，登录成功后可回到原页面
  if (!to.meta.public && !auth.isLoggedIn) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  // 已登录再访问登录页没有意义，直接送回首页
  if (to.path === '/login' && auth.isLoggedIn) {
    return { path: '/' }
  }
  // 后台管理仅管理员/教师可进，普通学生直接输入地址也会被拦回首页
  if (to.meta.manageOnly && !auth.canManage) {
    return { path: '/' }
  }
  // 教师申请审核仅管理员可进（教师也不能审身份申请）
  if (to.meta.adminOnly && !auth.isAdmin) {
    return { path: '/' }
  }
  // 校验通过，放行本次跳转
  return true
})

export default router
