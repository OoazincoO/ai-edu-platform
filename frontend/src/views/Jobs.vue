<!-- 页面用途：实习就业职位列表（选定稿样式：居中标题 + 双列岗位卡），支持关键词、分类、城市筛选与分页浏览，点击卡片进入详情，实时岗位走原文投递 -->
<template>
  <div class="page jobs-page">
    <div class="jobs-head">
      <p class="jobs-eyebrow">Career Opportunities</p>
      <h2 class="jobs-title">实习与就业广场</h2>
      <p class="jobs-sub" v-if="loadedOnce">共 {{ total }} 个职位——平台精选与 Remotive 实时同步的海外远程岗位，都在这里。</p>
      <p class="jobs-sub" v-else>正在加载职位…</p>
    </div>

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

    <p v-if="hasExternal" class="src-note">带「Remote」标记的是 Remotive 实时同步的海外远程岗位（每日同步），请通过原文链接投递；其余为平台职位，可站内投递。</p>

    <div v-loading="loading" class="job-grid">
      <template v-if="loading && items.length === 0">
        <article v-for="i in 4" :key="'sk' + i" class="job-card">
          <el-skeleton animated :rows="4" />
        </article>
      </template>
      <article v-for="j in items" :key="j.id" class="job-card" @click="router.push(`/jobs/${j.id}`)">
        <div class="jc-top">
          <span class="jc-company">{{ j.company_name }}</span>
          <span class="jc-badge" :class="{ remote: j.source === 'remotive' }">{{ j.source === 'remotive' ? 'Remote' : (j.city || '平台职位') }}</span>
        </div>
        <h3 class="jc-title">{{ j.title }}</h3>
        <p class="jc-salary" :class="{ dim: !j.salary || j.salary === '薪资面议' }">{{ j.salary || '薪资面议' }}</p>
        <p class="jc-desc">{{ descOf(j) }}</p>
        <div class="jc-tags">
          <span v-for="t in tagsOf(j)" :key="t" class="jc-tag">{{ t }}</span>
        </div>
        <div class="jc-foot">
          <span class="jc-meta">{{ j.category || '' }}<template v-if="j.city"> · {{ j.city }}</template></span>
          <button v-if="j.source === 'remotive' && j.external_url" class="jc-btn" @click.stop="openExternal(j)">去原文投递</button>
          <button v-else class="jc-btn" @click.stop="router.push(`/jobs/${j.id}`)">投递岗位</button>
        </div>
      </article>
    </div>
    <el-empty v-if="loadedOnce && !loading && items.length === 0" description="没有符合条件的职位" />
    <el-pagination v-if="loadedOnce" class="pager" background layout="prev, pager, next, total"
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
// 列表加载状态；loadedOnce 标记首轮数据已到达（到达前不显示总数/空态）
const loading = ref(false)
const loadedOnce = ref(false)
// 当前页职位列表与符合条件的职位总数
const items = ref([])
const total = ref(0)
// 后端提供的职位分类选项
const categories = ref([])
// 当前页是否含实时同步岗位（含则显示来源说明）
const hasExternal = ref(false)
// 职位列表查询参数：分类、关键词、城市与分页
const query = reactive({ category: '', keyword: '', city: '', page: 1, size: 10 })

// 卡片简介：取岗位职责文本，压掉换行后展示（CSS 再做两行裁剪）
function descOf(j) {
  return (j.duties || j.requirements || '').replace(/\s+/g, ' ').trim()
}
// 卡片标签：优先用技能字段拆分，没有技能时用分类兜底，最多 4 个
function tagsOf(j) {
  const raw = (j.skills || '').split(/[,，、/·]/).map((x) => x.trim()).filter(Boolean)
  const tags = raw.length ? raw : [j.category].filter(Boolean)
  return tags.slice(0, 4)
}
// 实时岗位投递：新窗口打开原文链接
function openExternal(j) { window.open(j.external_url, '_blank', 'noopener') }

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
    loadedOnce.value = true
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
.jobs-head { text-align: center; margin: 10px 0 20px; }
.jobs-eyebrow { margin: 0 0 8px; color: #0071e3; font-size: 13px; font-weight: 700; letter-spacing: 0.14em; text-transform: uppercase; }
.jobs-title { margin: 0 0 10px; font-size: 36px; font-weight: 800; letter-spacing: -0.01em; color: #1d1d1f; }
.jobs-sub { margin: 0; color: #6e6e73; font-size: 15.5px; }
.filter-card { margin-bottom: 14px; }
.src-note { color: #86868b; font-size: 13px; text-align: center; margin: 0 0 14px; }
.job-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 16px; }
.job-card { background: #fff; border: 1px solid #e8e8ed; border-radius: 18px; padding: 20px 22px 16px; cursor: pointer; transition: transform 0.22s ease, box-shadow 0.22s ease; display: flex; flex-direction: column; }
.job-card:hover { transform: translateY(-3px); box-shadow: 0 10px 28px rgba(0, 0, 0, 0.07); }
.jc-top { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.jc-company { color: #6e6e73; font-size: 13.5px; font-weight: 600; }
.jc-badge { background: #f5f5f7; color: #6e6e73; border-radius: 999px; padding: 3px 11px; font-size: 12px; white-space: nowrap; }
.jc-badge.remote { background: #e8f1fd; color: #0071e3; }
.jc-title { margin: 8px 0 4px; font-size: 19.5px; font-weight: 800; color: #1d1d1f; line-height: 1.35; }
.jc-salary { margin: 0 0 8px; font-size: 14.5px; font-weight: 700; color: #1d1d1f; }
.jc-salary.dim { color: #86868b; font-weight: 600; }
.jc-desc { margin: 0 0 12px; color: #6e6e73; font-size: 13.5px; line-height: 1.6; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; flex: 1; }
.jc-tags { display: flex; gap: 7px; flex-wrap: wrap; margin-bottom: 14px; }
.jc-tag { background: #f5f5f7; color: #515154; border-radius: 999px; padding: 4px 11px; font-size: 12.5px; }
.jc-foot { display: flex; justify-content: space-between; align-items: center; border-top: 1px solid #f0f0f2; padding-top: 13px; }
.jc-meta { color: #86868b; font-size: 13px; }
.jc-btn { background: #0071e3; color: #fff; border: none; border-radius: 999px; padding: 8px 20px; font-size: 13.5px; font-weight: 600; cursor: pointer; }
.jc-btn:hover { background: #0077ed; }
.pager { justify-content: center; margin-top: 20px; display: flex; }
@media (max-width: 820px) { .job-grid { grid-template-columns: 1fr; } .jobs-title { font-size: 29px; } }
</style>
