<!-- 页面用途：教师教学待办收件箱：聚合更换申请/待批改/待评分实训/临近截止/
     学情预警五类待处理事项，可处理跳转、延后（24 小时）、忽略，并支持批量
     操作与撤销上一次；状态由后端 TeacherTodoState 持久化，刷新不复活 -->
<template>
  <div class="page teacher-todos">
    <div class="tt-head">
      <div>
        <h1 class="tt-title">教学待办</h1>
        <p class="tt-sub">你名下课程里需要处理的事都在这里，共 {{ countsTotal }} 项待处理、当前可见 {{ items.length }} 项。</p>
      </div>
      <el-button :disabled="!lastAction" @click="undoLast">撤销上一次</el-button>
    </div>

    <el-tabs v-model="activeTab" class="tt-tabs">
      <el-tab-pane name="all">
        <template #label>全部 <el-badge :value="items.length" :hidden="items.length === 0" type="primary" class="tab-badge" /></template>
      </el-tab-pane>
      <el-tab-pane v-for="t in TYPES" :key="t.key" :name="t.key">
        <template #label>{{ t.label }} <el-badge :value="visibleCount(t.key)" :hidden="visibleCount(t.key) === 0" type="primary" class="tab-badge" /></template>
      </el-tab-pane>
    </el-tabs>

    <div class="tt-toolbar">
      <el-checkbox :model-value="allChecked" :indeterminate="someChecked" @change="toggleAll">全选当前列表</el-checkbox>
      <el-button size="small" :disabled="selected.length === 0" @click="batch('defer')">批量延后</el-button>
      <el-button size="small" :disabled="selected.length === 0" @click="batch('ignore')">批量忽略</el-button>
      <span v-if="selected.length" class="tt-sel">已选 {{ selected.length }} 项</span>
    </div>

    <div v-loading="loading">
      <el-empty v-if="!loading && shownItems.length === 0"
        description="暂无待办，都处理完了，安心备课" />
      <el-card v-for="it in shownItems" :key="it.todo_key" class="todo-card" shadow="never">
        <div class="todo-row">
          <el-checkbox :model-value="selected.includes(it.todo_key)"
            @change="(v) => toggleOne(it.todo_key, v)" />
          <el-tag size="small" :type="typeTag(it.type)" class="todo-tag">{{ typeLabel(it.type) }}</el-tag>
          <div class="todo-main">
            <div class="todo-title">{{ it.title }}</div>
            <div class="todo-detail">{{ it.detail }}</div>
            <div class="todo-meta">
              <span v-if="it.course_title">{{ it.course_title }}</span>
              <span v-if="it.deadline">截止 {{ fmtTime(it.deadline) }}</span>
              <span v-else-if="it.created_at">{{ fmtTime(it.created_at) }}</span>
            </div>
          </div>
          <div class="todo-actions">
            <el-button size="small" type="primary" @click="goHandle(it)">处理</el-button>
            <el-button size="small" @click="act(it, 'defer')">明天</el-button>
            <el-button size="small" @click="act(it, 'ignore')">忽略</el-button>
          </div>
        </div>
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { teachingApi } from '../api'

const router = useRouter()

// 五类待办的展示顺序与文案（与后端聚合优先级一致）
const TYPES = [
  { key: 'change_request', label: '更换申请' },
  { key: 'grade', label: '待批改' },
  { key: 'practice_grade', label: '实训评分' },
  { key: 'deadline', label: '临近截止' },
  { key: 'warning', label: '学情预警' }
]
const TAG_TYPES = { change_request: 'danger', grade: 'warning', practice_grade: 'success', deadline: 'primary', warning: 'info' }

const loading = ref(true)
const items = ref([])
const counts = ref({})
const activeTab = ref('all')
const selected = ref([])
// 最近一次状态操作（供「撤销上一次」整批还原）：{ keys: [...], action }
const lastAction = ref(null)

const countsTotal = computed(() =>
  TYPES.reduce((s, t) => s + (counts.value[t.key]?.total || 0), 0))
const shownItems = computed(() =>
  activeTab.value === 'all' ? items.value : items.value.filter((i) => i.type === activeTab.value))
const allChecked = computed(() =>
  shownItems.value.length > 0 && shownItems.value.every((i) => selected.value.includes(i.todo_key)))
const someChecked = computed(() =>
  !allChecked.value && shownItems.value.some((i) => selected.value.includes(i.todo_key)))

function visibleCount(key) { return counts.value[key]?.visible || 0 }
function typeLabel(key) { return TYPES.find((t) => t.key === key)?.label || key }
function typeTag(key) { return TAG_TYPES[key] || 'info' }
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }
function errMsg(e) { return e?.response?.data?.detail || '操作失败，请稍后重试' }

async function load() {
  loading.value = true
  try {
    const res = await teachingApi.teacherTodos()
    items.value = res.items || []
    counts.value = res.counts || {}
    selected.value = selected.value.filter((k) => items.value.some((i) => i.todo_key === k))
  } catch (e) { ElMessage.error(errMsg(e)) } finally { loading.value = false }
}

function toggleOne(key, v) {
  selected.value = v ? [...selected.value, key] : selected.value.filter((k) => k !== key)
}
function toggleAll(v) {
  const keys = shownItems.value.map((i) => i.todo_key)
  selected.value = v
    ? [...new Set([...selected.value, ...keys])]
    : selected.value.filter((k) => !keys.includes(k))
}

function goHandle(it) {
  if (it.jump?.path) router.push({ path: it.jump.path, query: it.jump.query || {} })
}

// 单项延后/忽略：落状态后本地移除并刷新计数，记入 lastAction 供撤销
async function act(it, action) {
  try {
    await teachingApi.todoState({ todo_key: it.todo_key, action })
    lastAction.value = { keys: [it.todo_key], action }
    ElMessage.success(action === 'defer' ? '已延后，明天再提醒你' : '已忽略，不会再出现')
    await load()
  } catch (e) { ElMessage.error(errMsg(e)) }
}

async function batch(action) {
  const keys = [...selected.value]
  if (!keys.length) return
  try {
    for (const k of keys) await teachingApi.todoState({ todo_key: k, action })
    lastAction.value = { keys, action }
    selected.value = []
    ElMessage.success(`已${action === 'defer' ? '延后' : '忽略'} ${keys.length} 项`)
    await load()
  } catch (e) { ElMessage.error(errMsg(e)) }
}

// 撤销上一次：把那批 key 逐个 restore（后端删状态行），整批复现
async function undoLast() {
  if (!lastAction.value) return
  try {
    for (const k of lastAction.value.keys) {
      await teachingApi.todoState({ todo_key: k, action: 'restore' })
    }
    lastAction.value = null
    ElMessage.success('已撤销')
    await load()
  } catch (e) { ElMessage.error(errMsg(e)) }
}

onMounted(load)
</script>

<style scoped>
.tt-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.tt-title { margin: 0 0 6px; font-size: 24px; }
.tt-sub { margin: 0; color: var(--el-text-color-secondary); font-size: 13px; }
.tt-tabs { margin-top: 10px; }
.tab-badge { margin-left: 4px; }
.tt-toolbar { display: flex; align-items: center; gap: 10px; margin: 6px 0 12px; flex-wrap: wrap; }
.tt-sel { color: var(--el-text-color-secondary); font-size: 13px; }
.todo-card { margin-bottom: 10px; }
.todo-row { display: flex; align-items: flex-start; gap: 10px; }
.todo-tag { flex: none; margin-top: 2px; }
.todo-main { flex: 1; min-width: 0; }
.todo-title { font-weight: 600; font-size: 15px; }
.todo-detail { color: var(--el-text-color-regular); font-size: 13px; margin-top: 3px; word-break: break-word; }
.todo-meta { color: var(--el-text-color-secondary); font-size: 12px; margin-top: 4px; display: flex; gap: 12px; flex-wrap: wrap; }
.todo-actions { flex: none; display: flex; gap: 6px; flex-wrap: wrap; }
</style>
