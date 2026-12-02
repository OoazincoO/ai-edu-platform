<!-- 页面用途：AI 功能占位页，对尚未上线的 AI 功能展示功能名与“下一阶段上线”提示 -->
<template>
  <div class="page">
    <el-card>
      <el-empty :description="`${name} · 下一阶段上线`">
        <template #image>
          <el-icon :size="72" color="#409eff"><MagicStick /></el-icon>
        </template>
        <p class="hint">该 AI 功能将在下一阶段（阶段 C / D）接入大模型接口后上线，敬请期待。</p>
      </el-empty>
    </el-card>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

// 当前路由，用于读取路由元信息中的功能名称
const route = useRoute()
// 展示的功能名称：优先取 meta.aiName，其次取 meta.title，都没有时用默认文案
const name = computed(() => route.meta.aiName || route.meta.title || 'AI 功能')
</script>

<style scoped>
.hint { color: #909399; font-size: 13px; }
</style>
