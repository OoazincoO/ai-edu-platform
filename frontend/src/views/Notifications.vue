<!-- 页面用途：学习提醒（通知）列表页，支持手动扫描生成提醒、点击单条标已读、全部标已读与分页 -->
<template>
  <div class="page">
    <el-card>
      <div class="toolbar">
        <h3 class="t">学习提醒 <el-badge v-if="unread > 0" :value="unread" type="danger" /></h3>
        <div class="ops">
          <el-button :loading="generating" @click="generate">扫描生成提醒</el-button>
          <el-button type="primary" :disabled="unread === 0" @click="readAll">全部标为已读</el-button>
        </div>
      </div>
      <p class="meta">系统会根据你的学习记录（≥7 天未更新且未学完）与收藏课程动态生成提醒：后端定时自动扫描，打开本页也会自动刷新一次；「扫描生成提醒」可手动立即再扫一次。点击通知标为已读，带关联的通知会直接跳到对应课程/职位。</p>
    </el-card>

    <el-card style="margin-top:12px" v-loading="loading">
      <el-empty v-if="items.length === 0" description="暂无通知" />
      <div v-for="n in items" :key="n.id" class="item" :class="{ unread: !n.is_read }" @click="onItemClick(n)">
        <div class="i-head">
          <el-tag size="small" :type="n.type === '课程更新' ? 'success' : n.type === '计划到期' ? 'warning' : 'info'">{{ n.type }}</el-tag>
          <b class="i-title">{{ n.title }}</b>
          <span v-if="!n.is_read" class="dot" />
          <span class="meta">{{ fmtTime(n.created_at) }}</span>
        </div>
        <p class="i-content">{{ n.content }}</p>
      </div>
      <el-pagination v-if="total > size" class="pager" layout="prev, pager, next"
        :total="total" :page-size="size" :current-page="page" @current-change="onPage" />
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { notificationApi } from '../api'

// 路由跳转：点击带关联的通知直达对应课程/职位（审计#25）
const router = useRouter()

// 通知列表、总数与未读数（用于标题角标和按钮可用状态）
const items = ref([])
const total = ref(0)
const unread = ref(0)
// 分页状态：当前页码与每页条数
const page = ref(1)
const size = ref(20)
// 列表加载、扫描生成各自的进行中状态
const loading = ref(false)
const generating = ref(false)

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 按当前分页加载通知，并同步总数与未读数
async function load() {
  loading.value = true
  try {
    const res = await notificationApi.list({ page: page.value, size: size.value })
    items.value = res.items
    total.value = res.total
    unread.value = res.unread_count
  } finally { loading.value = false }
}

// 手动触发一次扫描生成提醒，提示新生成条数后回到第一页重新加载
async function generate() {
  generating.value = true
  try {
    const res = await notificationApi.generate()
    ElMessage.success(res.created > 0 ? `新生成 ${res.created} 条提醒` : '暂无新提醒')
    page.value = 1
    await load()
  } finally { generating.value = false }
}

// 点击一条未读通知时将其标为已读，并本地扣减未读数，避免整页刷新
async function markRead(n) {
  if (n.is_read) return
  await notificationApi.read(n.id)
  n.is_read = true
  unread.value = Math.max(0, unread.value - 1)
}

// 点击通知：先标已读，带关联对象时直接跳转（课程提醒→课程详情、就业通知→职位详情）
async function onItemClick(n) {
  await markRead(n)
  if (n.related_type === 'course' && n.related_id) router.push(`/courses/${n.related_id}`)
  else if (n.related_type === 'job' && n.related_id) router.push(`/jobs/${n.related_id}`)
  else if (n.related_type === 'assignment' && n.related_id) router.push({ path: '/teaching', query: { course_id: n.related_id, tab: 'assign' } })
  else if (n.related_type === 'exam' && n.related_id) router.push({ path: '/teaching', query: { course_id: n.related_id, tab: 'exam' } })
}

// 全部标为已读：调接口后本地把当前列表全部置为已读并清零未读数
async function readAll() {
  await notificationApi.readAll()
  items.value.forEach((n) => { n.is_read = true })
  unread.value = 0
  ElMessage.success('已全部标为已读')
}

// 分页切换：更新页码后重新加载
function onPage(p) { page.value = p; load() }

// 页面挂载时加载第一页通知
onMounted(load)
</script>

<style scoped>
.toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.t { margin: 0; display: flex; align-items: center; gap: 8px; }
.ops { display: flex; gap: 8px; flex-wrap: wrap; }
.meta { color: #909399; font-size: 13px; line-height: 1.7; }
.item { border-top: 1px solid #ebeef5; padding: 12px 6px; cursor: pointer; }
.item:first-of-type { border-top: none; }
.item.unread { background: #f0f7ff; }
.i-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.i-title { flex: 1; min-width: 0; }
.dot { width: 8px; height: 8px; border-radius: 50%; background: #f56c6c; flex: none; }
.i-content { margin: 6px 0 0; color: #606266; line-height: 1.7; font-size: 14px; }
.pager { margin-top: 12px; justify-content: center; }
</style>
