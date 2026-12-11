// 文件用途：前端应用入口，创建 Vue 应用并挂载 Pinia 状态管理、路由和 Element Plus 组件库
import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
// Element Plus 官方深色变量（html.dark 生效）与本站主题变量/切换动效（须在其后，覆盖定制项）
import 'element-plus/theme-chalk/dark/css-vars.css'
import './theme.css'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'
import App from './App.vue'
import router from './router'
import { installMotion } from './utils/motion'

// 创建以 App 为根组件的 Vue 应用实例
const app = createApp(App)
// 遍历并全局注册全部 Element Plus 图标组件，使各页面可直接按组件名使用图标
for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(key, component)
}
// 安装 Pinia 状态管理插件
app.use(createPinia())
// 安装路由插件
app.use(router)
// 安装 Element Plus 组件库插件（中文语言包：确认框/分页/日期/空表等内置文案与全站中文界面一致）
app.use(ElementPlus, { locale: zhCn })
// 将应用挂载到页面中 id 为 app 的元素上
app.mount('#app')
// 安装全站手感层（卡片入场弹簧 + 弹窗锚定缩放，见 utils/motion.js）
installMotion()
