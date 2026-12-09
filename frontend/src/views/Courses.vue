<!-- 页面用途：课程广场，支持关键词搜索与类别/技术体系/方向/等级/费用多维筛选、排序和分页浏览课程 -->
<template>
  <div class="page">
    <el-card class="filter-card">
      <el-form :model="query" label-width="76px">
        <el-row :gutter="12">
          <el-col :xs="24" :sm="12" :md="8">
            <el-form-item label="搜索">
              <el-input v-model="query.keyword" placeholder="课程名 / 讲师名" clearable @keyup.enter="reload" @clear="reload">
                <template #append><el-button :icon="Search" @click="reload" /></template>
              </el-input>
            </el-form-item>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-form-item label="类别">
              <el-select v-model="query.category" placeholder="全部" clearable @change="reload">
                <el-option v-for="c in filters.categories" :key="c" :label="c" :value="c" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-form-item label="技术体系">
              <el-select v-model="query.tech_system" placeholder="全部" clearable @change="reload">
                <el-option v-for="c in filters.tech_systems" :key="c" :label="c" :value="c" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-form-item label="技术方向">
              <el-select v-model="query.direction" placeholder="全部" clearable @change="reload">
                <el-option v-for="c in filters.directions" :key="c" :label="c" :value="c" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-form-item label="等级">
              <el-select v-model="query.level" placeholder="全部" clearable @change="reload">
                <el-option v-for="c in filters.levels" :key="c" :label="c" :value="c" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-form-item label="费用">
              <el-select v-model="freeVal" placeholder="全部" clearable @change="onFreeChange">
                <el-option label="免费" value="true" />
                <el-option label="付费" value="false" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="12" :sm="6" :md="4">
            <el-form-item label="排序">
              <el-select v-model="query.sort_by" @change="reload">
                <el-option label="上架时间" value="created_at" />
                <el-option label="报名人数" value="learner_count" />
                <el-option label="评分高低" value="rating" />
              </el-select>
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
    </el-card>

    <p class="total" v-if="loadedOnce">共 {{ total }} 门课程</p>
    <p class="total" v-else>正在加载课程…</p>
    <div v-loading="loading" class="card-grid">
      <template v-if="loading && items.length === 0">
        <el-card v-for="i in 6" :key="'sk' + i" class="course-card">
          <el-skeleton animated>
            <template #template>
              <el-skeleton-item variant="image" style="height: 140px; border-radius: 10px;" />
              <div style="padding: 12px 0 2px;">
                <el-skeleton-item variant="h3" style="width: 60%;" />
                <el-skeleton-item variant="text" style="margin-top: 10px;" />
                <el-skeleton-item variant="text" style="width: 45%; margin-top: 8px;" />
              </div>
            </template>
          </el-skeleton>
        </el-card>
      </template>
      <el-card v-for="c in items" :key="c.id" class="course-card" shadow="hover" @click="goDetail(c.id)">
        <img v-if="coverFor(c)" class="cover-img" :src="coverFor(c)" :alt="c.title" loading="lazy" />
        <div v-else class="cover">{{ c.title.slice(0, 2) }}</div>
        <h3 class="c-title">{{ c.title }}</h3>
        <div class="tags">
          <el-tag size="small">{{ c.category }}</el-tag>
          <el-tag size="small" type="info">{{ c.tech_system || '-' }}</el-tag>
          <el-tag size="small" type="warning">{{ c.level || '-' }}</el-tag>
          <el-tag v-if="c.kind === 'practice'" size="small" type="primary">实训课</el-tag>
          <el-tag v-if="c.enroll_mode === 'redeem'" size="small" type="warning">兑换码课程</el-tag>
          <el-tag v-else size="small" :type="c.is_free ? 'success' : 'danger'">{{ c.is_free ? '免费' : '¥' + c.price }}</el-tag>
        </div>
        <p class="meta">讲师：{{ c.teacher_name || '-' }} · {{ c.learner_count }} 人在学</p>
        <el-rate :model-value="c.rating" disabled allow-half show-score :score-template="c.rating ? String(c.rating) : '暂无评分'" />
      </el-card>
    </div>
    <el-empty v-if="loadedOnce && !loading && items.length === 0" description="没有符合条件的课程" />
    <el-pagination v-if="loadedOnce" class="pager" background layout="prev, pager, next, total"
      :total="total" :page-size="query.size" :current-page="query.page" @current-change="onPage" />
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import { courseApi } from '../api'
import { coverFor } from '../utils/covers'

// 路由跳转对象，用于进入课程详情；route 用于读取首页搜索带过来的 keyword 参数
const router = useRouter()
const route = useRoute()
// 列表加载状态；loadedOnce 标记首轮数据已到达（到达前不显示总数/空态，避免误导）
const loading = ref(false)
const loadedOnce = ref(false)
// 当前页课程列表与符合条件的课程总数
const items = ref([])
const total = ref(0)
// 费用筛选的下拉原始值（字符串 true/false），需转换后再写入查询参数
const freeVal = ref('')
// 后端提供的筛选项集合：类别、技术体系、技术方向、等级
const filters = reactive({ categories: [], tech_systems: [], directions: [], levels: [] })
// 课程列表查询参数：各筛选条件、关键词、排序字段与分页；kind 由首页入口卡带入（实训课）不走下拉
const query = reactive({
  category: '', tech_system: '', direction: '', level: '', kind: '',
  keyword: '', sort_by: 'created_at', page: 1, size: 12
})

// 清理查询参数：去掉空字符串和空值字段，避免把无意义的空条件传给后端
function cleanParams() {
  const p = { ...query }
  Object.keys(p).forEach((k) => { if (p[k] === '' || p[k] == null) delete p[k] })
  return p
}

// 筛选条件变化时回到第一页重新查询
async function reload() {
  query.page = 1
  await load()
}

// 按当前查询参数加载课程列表与总数
async function load() {
  loading.value = true
  try {
    const res = await courseApi.list(cleanParams())
    items.value = res.items || []
    total.value = res.total || 0
    loadedOnce.value = true
  } finally { loading.value = false }
}

// 费用筛选变化：把下拉字符串转换成布尔值（清空时为 undefined）后重新查询
function onFreeChange(v) {
  query.is_free = v === '' ? undefined : v === 'true'
  reload()
}

// 分页切换：更新页码后加载对应页
function onPage(p) {
  query.page = p
  load()
}

// 点击课程卡片进入该课程详情页
function goDetail(id) {
  router.push(`/courses/${id}`)
}

// 页面挂载时先拉取筛选项（失败不阻断列表）；若从首页搜索跳入则预填关键词，再加载第一页课程
onMounted(async () => {
  if (route.query.keyword) query.keyword = String(route.query.keyword)
  if (route.query.category) query.category = String(route.query.category)
  if (route.query.kind) query.kind = String(route.query.kind)
  try { Object.assign(filters, await courseApi.filters()) } catch { /* 忽略 */ }
  load()
})
</script>

<style scoped>
.filter-card { margin-bottom: 14px; }
.total { color: #606266; margin: 4px 0 12px; }
.course-card { cursor: pointer; transition: transform 0.22s ease; }
.course-card:hover { transform: translateY(-4px); }
.cover { height: 140px; border-radius: 18px; background: linear-gradient(120deg, #0071e3 0%, #0090ff 52%, #64d2ff 100%); color: #fff; display: flex; align-items: center; justify-content: center; font-size: 34px; font-weight: 700; letter-spacing: 4px; margin-bottom: 12px; box-shadow: none; border-radius: 18px; }
.cover-img { width: 100%; height: 140px; object-fit: cover; border-radius: 10px; margin-bottom: 12px; display: block; }
.c-title { margin: 0 0 8px; font-size: 16px; font-weight: 600; color: #1f2430; }
.tags { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 8px; }
.meta { color: #909399; font-size: 13px; margin: 0 0 6px; }
.pager { margin-top: 16px; justify-content: center; display: flex; }
</style>
