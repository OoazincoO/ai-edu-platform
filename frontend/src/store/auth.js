// 文件用途：全局登录状态仓库，管理令牌与当前用户、角色判断，并与 localStorage 同步实现刷新后保持登录
import { defineStore } from 'pinia'
import { authApi } from '../api'

// 角色编码到中文名称的映射，供页面展示当前用户角色
export const ROLE_NAMES = {
  admin: '管理员',
  teacher: '教师',
  student: '学生'
}

// 登录状态仓库定义：state 存登录态，getters 派生角色判断，actions 封装登录/退出等变更操作
export const useAuthStore = defineStore('auth', {
  // 初始状态从 localStorage 恢复，这样刷新页面后仍能保持登录
  state: () => ({
    // 登录令牌，未登录时为空字符串
    token: localStorage.getItem('edu_token') || '',
    // 当前登录用户对象，未登录时为 null
    user: JSON.parse(localStorage.getItem('edu_user') || 'null')
  }),
  // 派生状态：统一提供登录与角色判断，避免各页面重复写角色比较逻辑
  getters: {
    // 是否已登录：有令牌即视为已登录
    isLoggedIn: (s) => !!s.token,
    // 当前用户是否为管理员
    isAdmin: (s) => s.user?.role === 'admin',
    // 当前用户是否为教师
    isTeacher: (s) => s.user?.role === 'teacher',
    // 是否有后台管理权限：管理员和教师均可管理
    canManage: (s) => ['admin', 'teacher'].includes(s.user?.role),
    // 当前角色的中文名称，无角色时返回空字符串
    roleName: (s) => ROLE_NAMES[s.user?.role] || s.user?.role || ''
  },
  actions: {
    // 登录：调用登录接口后同步保存令牌与用户到仓库和 localStorage，并返回用户对象
    async login(username, password) {
      const res = await authApi.login(username, password)
      this.token = res.access_token
      this.user = res.user
      localStorage.setItem('edu_token', res.access_token)
      localStorage.setItem('edu_user', JSON.stringify(res.user))
      return res.user
    },
    // 更新当前用户并同步写入 localStorage，供资料修改后刷新用户信息使用
    setUser(user) {
      this.user = user
      localStorage.setItem('edu_user', JSON.stringify(user))
    },
    // 从后端拉取最新当前用户信息并同步到仓库，返回该用户对象
    async fetchMe() {
      const user = await authApi.me()
      this.setUser(user)
      return user
    },
    // 退出登录：清空仓库与 localStorage 中的令牌和用户，彻底结束本地登录态
    logout() {
      this.token = ''
      this.user = null
      localStorage.removeItem('edu_token')
      localStorage.removeItem('edu_user')
    }
  }
})
