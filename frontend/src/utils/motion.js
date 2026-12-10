// 文件用途：全站手感层安装器（apple-design skill §4/§7/§14）
// - 卡片入场：首页区块与课程/职位卡用 IntersectionObserver 触发，
//   ζ=1 临界阻尼弹簧（位移+透明度、轻微错峰）；渐进增强——
//   只有 JS 正常运行且未开启减弱动效时才施加初始态，
//   内容默认可见，绝不出现被动画藏住的情况
// - 弹窗锚定：记录最近一次 pointerdown 位置，Element Plus Dialog 出现时
//   把 transform-origin 锚到触发点附近，缩放动画由 theme.css 关键帧驱动
//   （不触碰组件库内部实现）
// 按下反馈与下拉菜单锚定缩放为纯 CSS，见 theme.css「手感层」一节。

import { Spring, prefersReducedMotion } from './spring'

// 入场动画目标：首页区块、精选课程卡、AI 助手卡、职位卡
const ENTRANCE_SELECTOR = '.home .dash-head, .home .panel, .course-card, .ai-card, .job-card'

// 最近一次按下位置（弹窗 transform-origin 锚点）
let lastPointer = null

function watchDialogOrigin() {
  document.addEventListener('pointerdown', (e) => {
    lastPointer = { x: e.clientX, y: e.clientY }
  }, { capture: true, passive: true })

  // Dialog 挂载/显示时把缩放原点锚到触发点（钳制在弹窗范围内）
  const apply = (dialog) => {
    if (!lastPointer || dialog.dataset.motionOrigin) return
    const r = dialog.getBoundingClientRect()
    if (!r.width || !r.height) return
    const ox = Math.min(100, Math.max(0, ((lastPointer.x - r.left) / r.width) * 100))
    const oy = Math.min(100, Math.max(0, ((lastPointer.y - r.top) / r.height) * 100))
    dialog.style.transformOrigin = `${ox}% ${oy}%`
    dialog.dataset.motionOrigin = '1'
  }
  const scan = () => document.querySelectorAll('.el-dialog').forEach(apply)
  new MutationObserver(scan).observe(document.body, { childList: true, subtree: true })
}

function installEntrance() {
  if (prefersReducedMotion() || !('IntersectionObserver' in window)) return

  let batch = []
  let batchTimer = null
  const flush = () => {
    const items = batch
    batch = []
    items.forEach((el, i) => {
      // 轻微错峰（每张间隔 45ms，上限 8 张），ζ=1 不回弹
      const delay = Math.min(i, 8) * 45
      setTimeout(() => {
        const s = new Spring(0).set(1, 0.5)
        s.onUpdate = (t) => {
          el.style.opacity = String(t)
          el.style.transform = `translateY(${((1 - t) * 14).toFixed(2)}px)`
        }
        s.onRest = () => {
          // 落位后清掉内联样式，交还给页面自身样式（含 hover 位移）
          el.style.opacity = ''
          el.style.transform = ''
        }
        s.to(1)
      }, delay)
    })
  }

  const io = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue
      io.unobserve(entry.target)
      batch.push(entry.target)
    }
    if (batch.length && !batchTimer) {
      batchTimer = setTimeout(() => { batchTimer = null; flush() }, 30)
    }
  }, { threshold: 0.08, rootMargin: '0px 0px -4% 0px' })

  const scan = () => {
    document.querySelectorAll(ENTRANCE_SELECTOR).forEach((el) => {
      if (el.dataset.motionIn || el.closest('.companion')) return
      el.dataset.motionIn = '1'
      // 初始态只在 JS 确认运行后施加（渐进增强）
      el.style.opacity = '0'
      el.style.transform = 'translateY(14px)'
      io.observe(el)
    })
  }

  // 路由切换/异步数据渲染后新出现的卡片同样入场（防抖扫描）
  let scanTimer = null
  new MutationObserver(() => {
    if (scanTimer) return
    scanTimer = setTimeout(() => { scanTimer = null; scan() }, 120)
  }).observe(document.body, { childList: true, subtree: true })
  scan()

  // 兜底：若某元素因布局原因始终未触发，3 秒后强制显示，绝不藏内容
  setInterval(() => {
    document.querySelectorAll('[data-motion-in]').forEach((el) => {
      if (el.style.opacity === '0') {
        const r = el.getBoundingClientRect()
        if (r.bottom > 0 && r.top < window.innerHeight) {
          el.style.opacity = ''
          el.style.transform = ''
        }
      }
    })
  }, 3000)
}

export function installMotion() {
  watchDialogOrigin()
  installEntrance()
}
