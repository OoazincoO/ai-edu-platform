// 文件用途：项目2前端的 Vite 构建与开发服务器配置，启用 Vue 插件，并设置开发端口与后端接口代理
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发环境把 /api 代理到项目2后端 http://localhost:8001
// （8000 留给项目1后端，避免两个项目联调时端口冲突）
// 导出 Vite 配置：启用 Vue 单文件组件支持，并配置开发服务器
export default defineConfig({
  plugins: [vue()],
  server: {
    // 开发服务器端口固定为 5174，与项目1前端区分，避免同时联调时冲突
    port: 5174,
    proxy: {
      '/api': {
        target: 'http://localhost:8001',
        changeOrigin: true
      }
    }
  }
})
