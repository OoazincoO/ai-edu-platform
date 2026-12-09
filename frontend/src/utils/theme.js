// 文件用途：全站深/浅色主题管理（Brilliant 式 View Transitions 圆形扩散切换）
// 机制：html.dark 类切换 + localStorage('zk-theme') 持久化；初始值由 index.html
// 内联脚本在渲染前依据存储/系统偏好（prefers-color-scheme）定好，本模块与之对齐。
import { ref } from 'vue'

const STORAGE_KEY = 'zk-theme'

// 当前主题（以 index.html 内联脚本已设置的 html.dark 为准，避免首屏不一致）
export const isDark = ref(
  typeof document !== 'undefined' && document.documentElement.classList.contains('dark')
)

// 应用主题：切换 html.dark 类、color-scheme 并持久化
export function applyTheme(dark) {
  const root = document.documentElement
  root.classList.toggle('dark', dark)
  root.style.colorScheme = dark ? 'dark' : 'light'
  isDark.value = dark
  try { localStorage.setItem(STORAGE_KEY, dark ? 'dark' : 'light') } catch { /* 忽略存储异常 */ }
}

// 降级路径：不支持 View Transitions 或用户要求减少动态效果时，
// 直接切换并给全站加 0.3s 的背景/文字/边框颜色过渡，动画结束后移除过渡类
function applyThemeWithFade(dark) {
  const root = document.documentElement
  root.classList.add('theme-fade')
  applyTheme(dark)
  window.setTimeout(() => root.classList.remove('theme-fade'), 380)
}

// 切换主题（Brilliant 本质实现）：
// 支持 View Transitions 时，以点击点为圆心让新主题快照用 clip-path: circle()
// 在约 550ms 内扩散揭示；深/浅两个方向统一采用「新快照在上扩散」的手感。
// origin: { x, y } 为切换按钮中心坐标（视口坐标系）
export function toggleTheme(origin) {
  const next = !isDark.value
  const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  if (!document.startViewTransition || reduceMotion) {
    applyThemeWithFade(next)
    return
  }
  const x = origin?.x ?? window.innerWidth / 2
  const y = origin?.y ?? 0
  const transition = document.startViewTransition(() => applyTheme(next))
  transition.ready
    .then(() => {
      // 终点半径：从点击点出发覆盖全屏所需的最大距离
      const endRadius = Math.hypot(
        Math.max(x, window.innerWidth - x),
        Math.max(y, window.innerHeight - y)
      )
      document.documentElement.animate(
        {
          clipPath: [
            `circle(0px at ${x}px ${y}px)`,
            `circle(${endRadius}px at ${x}px ${y}px)`
          ]
        },
        {
          duration: 550,
          easing: 'cubic-bezier(.4,0,.2,1)',
          pseudoElement: '::view-transition-new(root)'
        }
      )
    })
    .catch(() => { /* 动画失败不影响主题本身已切换 */ })
}
