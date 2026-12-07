<!-- 页面用途：实习就业职位列表，支持关键词、分类、城市筛选与分页浏览，点击职位卡片进入详情 -->
<template>
  <div class="page">
    <el-card class="filter-card">
      <el-form :model="query" label-width="60px">
        <el-row :gutter="12">
          <el-col :xs="24" :sm="10">
            <el-form-item label="搜索">
              <el-input v-model="query.keyword" placeholder="岗位名 / 公司名" clearable @keyup.enter="reload" @clear="reload">
                <template #append><el-button :icon="Search" @click="reload" /></template>
              </el-input>
            </el-form-item>
          </el-col>
          <el-col :xs="12" :sm="7">
            <el-form-item label="分类">
              <el-select v-model="query.category" placeholder="全部" clearable @change="reload">
                <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
              </el-select>
            </el-form-item>
          </el-col>
          <el-col :xs="12" :sm="7">
            <el-form-item label="城市">
              <el-input v-model="query.city" placeholder="如 广州" clearable @change="reload" @clear="reload" />
            </el-form-item>
          </el-col>
        </el-row>
      </el-form>
    </el-card>

    <p class="total">共 {{ total }} 个职位</p>
    <el-alert v-if="hasExternal" class="src-note" type="info" :closable="false"
      title="本页含 Remotive 实时同步岗位（海外远程职位，每日同步）；带「实时岗位」标记的职位请通过原文链接投递。" />
    <div v-loading="loading">
      <el-card v-for="j in items" :key="j.id" class="job-card" shadow="hover" @click="router.push(`/jobs/${j.id}`)">
        <el-row :gutter="12" align="middle">
          <el-col :xs="24" :sm="16">
            <h3 class="j-title">{{ j.title }} <el-tag size="small" type="info">{{ j.category || '' }}</el-tag>
              <el-tag v-if="j.source === 'remotive'" size="small" type="warning" class="src-tag">实时岗位</el-tag></h3>
            <p class="meta">{{ j.company_name }} · {{ j.city || '' }}</p>
          </el-col>
          <el-col :xs="24" :sm="8" class="salary-col">
            <span class="salary">{{ j.salary || '薪资面议' }}</span>
          </el-col>
        </el-row>
      </el-card>
    </div>
    <el-empty v-if="!loading && items.length === 0" description="没有符合条件的职位" />
    <el-pagination class="pager" background layout="prev, pager, next, total"
      :total="total" :page-size="query.size" :current-page="query.page" @current-change="onPage" />
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Search } from '@element-plus/icons-vue'
import { jobApi } from '../api'

// 路由跳转对象，用于进入职位详情（模板中直接调用）
const router = useRouter()
// 列表加载状态
const loading = ref(false)
// 当前页职位列表与符合条件的职位总数
const items = ref([])
const total = ref(0)
// 后端提供的职位分类选项
const categories = ref([])
// 当前页是否含实时同步岗位（含则显示来源说明）
const hasExternal = ref(false)
// 职位列表查询参数：分类、关键词、城市与分页
const query = reactive({ category: '', keyword: '', city: '', page: 1, size: 10 })

// 清理查询参数：去掉空字符串和空值字段，避免把无意义的空条件传给后端
function cleanParams() {
  const p = { ...query }
  Object.keys(p).forEach((k) => { if (p[k] === '' || p[k] == null) delete p[k] })
  return p
}

// 按当前查询参数加载职位列表与总数
async function load() {
  loading.value = true
  try {
    const res = await jobApi.list(cleanParams())
    items.value = res.items || []
    hasExternal.value = items.value.some((j) => j.source === 'remotive')
    total.value = res.total || 0
  } finally { loading.value = false }
}

// 筛选条件变化时回到第一页重新查询
function reload() { query.page = 1; load() }
// 分页切换：更新页码后加载对应页
function onPage(p) { query.page = p; load() }

// 页面挂载时先拉取职位分类（失败不阻断列表），再加载第一页职位
onMounted(async () => {
  try { categories.value = (await jobApi.categories()).categories || [] } catch { /* 忽略 */ }
  load()
})
</script>

<style scoped>
.filter-card { margin-bottom: 14px; }
.total { color: #606266; margin: 4px 0 12px; }
.src-note { margin-bottom: 12px; }
.src-tag { margin-left: 6px; }
.job-card { cursor: pointer; margin-bottom: 12px; transition: transform 0.22s ease, box-shadow 0.22s ease; }
.job-card:hover { transform: translateY(-3px); }
.j-title { margin: 0 0 6px; font-size: 16px; font-weight: 600; color: #1f2430; }
.meta { color: #909399; font-size: 13px; margin: 0; }
.salary { color: #f56c6c; font-weight: 700; }
.salary-col { text-align: right; }
@media (max-width: 640px) { .salary-col { text-align: left; margin-top: 6px; } }
.pager { margin-top: 8px; justify-content: center; display: flex; }
</style>
