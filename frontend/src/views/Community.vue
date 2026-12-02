<!-- 页面用途：学习社区帖子列表，支持按课程筛选与关键词搜索、登录后发帖、删除自己的帖子与分页浏览 -->
<template>
  <div class="page">
    <el-card>
      <div class="toolbar">
        <h3 class="t">学习社区</h3>
        <div class="filters">
          <el-select v-model="courseId" clearable placeholder="全部课程" style="width:200px" @change="reload">
            <el-option v-for="c in courseOptions" :key="c.id" :label="c.title" :value="c.id" />
          </el-select>
          <el-input v-model="keyword" placeholder="搜索帖子标题/内容" clearable style="width:220px"
            @keyup.enter="reload" @clear="reload" />
          <el-button type="primary" @click="reload">搜索</el-button>
        </div>
      </div>
      <p v-if="currentCourse" class="meta">当前只看课程《{{ currentCourse.title }}》的帖子，
        <el-button link type="primary" @click="clearCourse">查看全部</el-button></p>
    </el-card>

    <el-card style="margin-top:12px">
      <h4 class="st">发新帖</h4>
      <template v-if="auth.isLoggedIn">
        <el-input v-model="form.title" placeholder="帖子标题，如：装饰器怎么理解？" maxlength="150" show-word-limit />
        <el-select v-model="form.course_id" clearable placeholder="关联课程（可选）" style="width:100%;margin-top:10px">
          <el-option v-for="c in courseOptions" :key="c.id" :label="c.title" :value="c.id" />
        </el-select>
        <el-input v-model="form.content" type="textarea" :rows="3" style="margin-top:10px"
          placeholder="说说你的问题或学习心得…" />
        <el-button type="primary" style="margin-top:10px" :loading="posting" @click="submit">发布帖子</el-button>
      </template>
      <el-alert v-else type="info" :closable="false" title="登录后可发帖，游客可浏览帖子" />
    </el-card>

    <el-card style="margin-top:12px" v-loading="loading">
      <el-empty v-if="items.length === 0" description="暂无帖子，来发第一帖吧" />
      <div v-for="p in items" :key="p.id" class="post" @click="router.push(`/community/${p.id}`)">
        <div class="p-head">
          <b class="p-title">{{ p.title }}</b>
          <el-tag v-if="p.course_title" size="small" type="info">{{ p.course_title }}</el-tag>
        </div>
        <p class="p-content">{{ p.content }}</p>
        <div class="meta">
          <span>{{ p.nickname || ('用户' + p.user_id) }}</span>
          <span>{{ fmtTime(p.created_at) }}</span>
          <span>回复 {{ p.reply_count }}</span>
          <el-button link :type="p.liked_by_me ? 'primary' : 'default'" @click.stop="toggleLike(p)">
            点赞 {{ p.like_count || '' }}
          </el-button>
          <el-button v-if="auth.user && (p.user_id === auth.user.id || auth.isAdmin)" link type="danger"
            @click.stop="remove(p)">删除</el-button>
        </div>
      </div>
      <el-pagination v-if="total > size" class="pager" layout="prev, pager, next"
        :total="total" :page-size="size" :current-page="page" @current-change="onPage" />
    </el-card>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { communityApi, courseApi } from '../api'
import { useAuthStore } from '../store/auth'

// 当前路由（取 course_id 查询参数）、路由跳转与登录状态仓库
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

// 帖子列表与总数
const items = ref([])
const total = ref(0)
// 分页状态：当前页码与每页条数
const page = ref(1)
const size = ref(20)
// 列表加载与发帖提交状态
const loading = ref(false)
const posting = ref(false)
// 搜索关键词与按课程筛选的课程 ID（可由课程详情页跳转带入）
const keyword = ref('')
const courseId = ref(route.query.course_id ? Number(route.query.course_id) : null)
// 课程下拉选项（筛选与发帖关联课程共用）
const courseOptions = ref([])
// 发新帖表单：标题、内容与可选的关联课程，关联课程默认取当前筛选课程
const form = reactive({ title: '', content: '', course_id: courseId.value })
// 草稿暂存（审计#2）：写长帖时输入即存本地，刷新/被踢登录也不会丢；发布成功后清除
try {
  const draft = JSON.parse(localStorage.getItem('edu_draft_post') || 'null')
  if (draft && (draft.title || draft.content)) {
    Object.assign(form, { title: draft.title || '', content: draft.content || '', course_id: draft.course_id ?? form.course_id })
  }
} catch { /* 草稿损坏则忽略 */ }
watch(form, (v) => localStorage.setItem('edu_draft_post', JSON.stringify(v)), { deep: true })

// 当前筛选课程对象，用于在列表上方提示“只看某课程的帖子”
const currentCourse = computed(() => courseOptions.value.find((c) => c.id === courseId.value) || null)

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 加载课程下拉选项
async function loadCourses() {
  const res = await courseApi.list({ size: 100 })
  courseOptions.value = res.items
}

// 按当前分页、课程筛选与关键词加载帖子列表
async function load() {
  loading.value = true
  try {
    const res = await communityApi.listPosts({
      page: page.value, size: size.value,
      course_id: courseId.value || undefined,
      keyword: keyword.value || undefined
    })
    items.value = res.items
    total.value = res.total
  } finally { loading.value = false }
}

// 筛选/搜索变化时回到第一页重新查询
function reload() { page.value = 1; load() }
// 分页切换：更新页码后重新加载
function onPage(p) { page.value = p; load() }
// 清除课程筛选，查看全部帖子
function clearCourse() { courseId.value = null; reload() }

// 发布帖子：校验标题与内容非空后提交，清空标题/内容并回到第一页刷新列表
async function submit() {
  if (!form.title.trim() || !form.content.trim()) return ElMessage.warning('标题和内容不能为空')
  posting.value = true
  try {
    await communityApi.createPost({ ...form })
    ElMessage.success('帖子已发布')
    localStorage.removeItem('edu_draft_post')
    form.title = ''
    form.content = ''
    reload()
  } finally { posting.value = false }
}

// 点赞/取消点赞（审计#24）：以后端返回的计数与状态为准更新本地行
async function toggleLike(p) {
  if (!auth.isLoggedIn) return ElMessage.warning('请先登录')
  const res = await communityApi.like(p.id)
  p.liked_by_me = res.liked
  p.like_count = res.like_count
}

// 删除帖子（作者本人或管理员）：二次确认后调接口删除（其回复一并删除），再刷新当前列表
async function remove(p) {
  await ElMessageBox.confirm('确认删除这条帖子？其回复也会一并删除。', '提示', { type: 'warning' })
  await communityApi.remove(p.id)
  ElMessage.success('已删除')
  load()
}

// 页面挂载时先加载课程选项，再加载帖子列表
onMounted(async () => { await loadCourses(); await load() })
</script>

<style scoped>
.toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.t { margin: 0; }
.st { margin-top: 0; }
.filters { display: flex; gap: 8px; flex-wrap: wrap; }
.meta { color: #909399; font-size: 13px; display: flex; gap: 14px; align-items: center; flex-wrap: wrap; }
.post { border-top: 1px solid #ebeef5; padding: 12px 6px; cursor: pointer; }
.post:first-of-type { border-top: none; }
.post:hover { background: #fafafa; }
.p-head { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.p-title { font-size: 15px; }
.p-content { margin: 6px 0; color: #606266; line-height: 1.7; font-size: 14px;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.pager { margin-top: 12px; justify-content: center; }
@media (max-width: 640px) {
  .filters { width: 100%; }
  .filters .el-select, .filters .el-input { flex: 1; min-width: 140px; width: auto !important; }
}
</style>
