// 文件用途：封装全站共用的 axios 请求实例，统一处理接口前缀、登录令牌携带、响应解包与错误提示
import axios from 'axios'
import { ElMessage } from 'element-plus'

// baseURL 用相对 /api：开发时由 vite 代理到 localhost:8001（项目2后端），生产由部署层转发
const http = axios.create({
  baseURL: '/api',
  timeout: 30000
})

// 请求拦截器：自动带 JWT
// 为什么这样做：登录态只保存在 localStorage，统一在拦截器注入请求头，各业务接口就无需逐个手动拼令牌
http.interceptors.request.use((config) => {
  // 从本地存储读取当前登录令牌
  const token = localStorage.getItem('edu_token')
  // 有令牌时按 Bearer 格式写入 Authorization 请求头，供后端校验身份
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 滑动续期（审计#2）：401 时先用旧令牌调 /auth/refresh 换新令牌并自动重试原请求，
// 续期也失败才清登录态跳登录——长时间自习/写长帖时不再被直接踢下线丢内容。
// 用裸 axios 调 refresh，避免走本实例拦截器造成递归。
let refreshing = null
async function tryRefresh() {
  const old = localStorage.getItem('edu_token')
  if (!old) return null
  if (!refreshing) {
    refreshing = axios.post('/api/auth/refresh', null, {
      headers: { Authorization: `Bearer ${old}` }
    }).then((res) => {
      localStorage.setItem('edu_token', res.data.access_token)
      localStorage.setItem('edu_user', JSON.stringify(res.data.user))
      return res.data.access_token
    }).catch(() => null)
      .finally(() => { refreshing = null })
  }
  return refreshing
}

// 响应拦截器：直接返回 data；401 先尝试滑动续期重试，失败清登录态跳登录，其余错误统一提示后端 detail
http.interceptors.response.use(
  // 成功时只返回响应体，调用方无需再取 response.data
  (response) => response.data,
  async (error) => {
    // 取后端返回的 HTTP 状态码与错误详情，用于区分未登录和其他业务错误
    const status = error.response?.status
    const detail = error.response?.data?.detail
    const config = error.config || {}
    const isAuthCall = (config.url || '').includes('/auth/login') || (config.url || '').includes('/auth/refresh')
    if (status === 401 && !config._retried && !isAuthCall) {
      const newToken = await tryRefresh()
      if (newToken) {
        config._retried = true
        config.headers = config.headers || {}
        config.headers.Authorization = `Bearer ${newToken}`
        return http(config)
      }
    }
    if (status === 401 && isAuthCall) {
      // 登录/注册/续期接口自身的 401 是业务结果（如密码错误），直接提示后端
      // detail，不清登录态、不跳转——否则在登录页输错密码会毫无反应
      ElMessage.error(typeof detail === 'string' ? detail : '用户名或密码错误')
    } else if (status === 401) {
      localStorage.removeItem('edu_token')
      localStorage.removeItem('edu_user')
      if (window.location.pathname !== '/login') {
        ElMessage.error('登录已失效，请重新登录')
        window.location.href = '/login'
      } else {
        ElMessage.error(typeof detail === 'string' ? detail : '登录失败，请重试')
      }
    } else if (!error.config?.silent) {
      // silent 请求（如静默拉取尚未生成的评估）不弹全局错误提示，由调用方自行处理
      ElMessage.error(typeof detail === 'string' ? detail : (error.message || '请求失败'))
    }
    return Promise.reject(error)
  }
)

export default http
