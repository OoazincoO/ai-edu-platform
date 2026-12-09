<!-- 组件用途：深/浅色主题切换按钮（太阳/月亮），点击时把按钮中心坐标
     传给 theme.js，驱动 Brilliant 式圆形扩散 View Transition -->
<template>
  <button
    type="button"
    class="theme-toggle"
    :title="isDark ? '切换到浅色模式' : '切换到深色模式'"
    :aria-label="isDark ? '切换到浅色模式' : '切换到深色模式'"
    @click="onToggle"
  >
    <span :key="isDark ? 'sun' : 'moon'" class="tt-icon">
      <el-icon :size="18">
        <Sunny v-if="isDark" />
        <Moon v-else />
      </el-icon>
    </span>
  </button>
</template>

<script setup>
import { isDark, toggleTheme } from '../utils/theme'

// 点击：以按钮自身中心为扩散圆心（而非鼠标落点），保证每次手感一致
function onToggle(e) {
  const r = e.currentTarget.getBoundingClientRect()
  toggleTheme({ x: r.left + r.width / 2, y: r.top + r.height / 2 })
}
</script>

<style scoped>
.theme-toggle {
  display: inline-flex; align-items: center; justify-content: center;
  width: 34px; height: 34px; flex: none;
  border: none; border-radius: 999px; background: transparent;
  color: var(--app-text-2); cursor: pointer;
  transition: background 0.2s, color 0.2s;
}
.theme-toggle:hover { background: var(--app-hover); color: var(--app-primary-text); }
.tt-icon { display: inline-flex; animation: tt-in 0.45s cubic-bezier(.4, 0, .2, 1); }
/* 图标微动效：切换时新图标旋转放大入场（太阳/月亮形变感） */
@keyframes tt-in {
  from { transform: rotate(-120deg) scale(0.4); opacity: 0; }
  to { transform: rotate(0deg) scale(1); opacity: 1; }
}
@media (prefers-reduced-motion: reduce) {
  .tt-icon { animation: none; }
}
</style>
