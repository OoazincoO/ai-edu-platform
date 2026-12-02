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

// 响应拦截器：直接返回 data；401 清登录态跳登录，其余错误统一提示后端 detail
// 为什么这样做：业务代码只关心响应体数据；401 说明令牌失效或未登录，必须清掉本地登录态防止用过期身份反复请求
http.interceptors.response.use(
  // 成功时只返回响应体，调用方无需再取 response.data
  (response) => response.data,
  (error) => {
    // 取后端返回的 HTTP 状态码与错误详情，用于区分未登录和其他业务错误
    const status = error.response?.status
    const detail = error.response?.data?.detail
    if (status === 401) {
      localStorage.removeItem('edu_token')
      localStorage.removeItem('edu_user')
      if (window.location.pathname !== '/login') {
        ElMessage.error('登录已失效，请重新登录')
        window.location.href = '/login'
      }
    } else {
      ElMessage.error(typeof detail === 'string' ? detail : (error.message || '请求失败'))
    }
    return Promise.reject(error)
  }
)

export default http
