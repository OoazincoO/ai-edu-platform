<!-- 页面用途：职位详情页，展示公司与岗位信息，支持收藏（感兴趣）、提交简历申请职位，并可跳转按该职位进行 AI 面试 -->
<template>
  <div class="page">
    <el-button link :icon="ArrowLeft" @click="router.back()">返回</el-button>
    <el-card v-if="loading && !job" class="head">
      <el-skeleton animated>
        <template #template>
          <el-skeleton-item variant="h1" style="width: 45%;" />
          <el-skeleton-item variant="text" style="width: 30%; margin-top: 14px;" />
          <el-skeleton-item variant="h3" style="width: 20%; margin-top: 26px;" />
          <el-skeleton-item variant="text" style="margin-top: 10px;" />
          <el-skeleton-item variant="text" style="width: 70%; margin-top: 8px;" />
          <el-skeleton-item variant="h3" style="width: 20%; margin-top: 26px;" />
          <el-skeleton-item variant="text" style="margin-top: 10px;" />
          <el-skeleton-item variant="text" style="width: 55%; margin-top: 8px;" />
        </template>
      </el-skeleton>
    </el-card>
    <el-empty v-if="!loading && !job" description="职位不存在或加载失败，请返回列表重试" />
    <template v-if="job">
      <el-card class="head">
        <h2 class="title">{{ job.title }}</h2>
        <div class="tags">
          <el-tag>{{ job.category || '其他' }}</el-tag>
          <el-tag type="info">{{ job.city || '' }}</el-tag>
          <el-tag type="danger">{{ job.salary || '薪资面议' }}</el-tag>
          <el-tag v-if="job.status === 0" type="danger">已下架</el-tag>
          <el-tag v-if="job.source === 'remotive'" type="warning">实时岗位 · 来源 Remotive</el-tag>
        </div>
        <h3>公司介绍</h3>
        <p class="text"><b>{{ job.company_name }}</b></p>
        <p class="text">{{ job.company_intro || '暂无介绍' }}</p>
        <h3>岗位职责</h3>
        <p class="text">{{ job.duties || '暂无' }}</p>
        <h3>任职要求</h3>
        <p class="text">{{ job.requirements || '暂无' }}</p>
        <div class="actions">
          <el-button size="large" :type="isFavorite ? 'warning' : 'default'" @click="toggleFav">
            <el-icon><Star /></el-icon>{{ isFavorite ? '已感兴趣' : '收藏（感兴趣）' }}
          </el-button>
          <template v-if="job.source === 'remotive'">
            <el-button size="large" type="primary" @click="openExternal">去原文投递</el-button>
          </template>
          <template v-else>
            <el-button v-if="!myApplication" size="large" type="primary" @click="applyVisible = true">申请职位</el-button>
            <el-button v-else size="large" type="success" disabled>已申请（{{ myApplication.status }}）</el-button>
          </template>
          <el-button size="large" type="warning" @click="router.push({ path: '/ai/interview', query: { job_id: id } })">申请 AI 面试</el-button>
        </div>
        <el-alert v-if="myApplication?.review_remark" class="remark" type="info" :closable="false"
          :title="`审核评语：${myApplication.review_remark}`" />
      </el-card>
    </template>

    <el-dialog v-model="applyVisible" title="申请职位 · 提交简历" width="min(560px, 94vw)">
      <el-form label-width="86px">
        <el-form-item label="简历文本">
          <el-input v-model="applyForm.resume_text" type="textarea" :rows="6" placeholder="粘贴你的简历内容（教育背景、技能、项目经历…）" />
        </el-form-item>
        <el-form-item label="简历链接">
          <el-input v-model="applyForm.resume_url" placeholder="简历文件 URL（与文本二选一即可）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="applyVisible = false">取消</el-button>
        <el-button type="primary" :loading="applying" @click="submitApply">提交申请</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft } from '@element-plus/icons-vue'
import { jobApi } from '../api'
import { useAuthStore } from '../store/auth'

// 当前路由、路由跳转与登录状态仓库
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
// 路由参数中的职位 ID（字符串转数字）
const id = Number(route.params.id)

// 详情加载状态
const loading = ref(false)
// 职位详情、当前用户是否已收藏、当前用户对该职位的申请记录（有则禁止重复申请）
const job = ref(null)
const isFavorite = ref(false)
const myApplication = ref(null)
// 申请弹窗显隐与提交状态
const applyVisible = ref(false)
const applying = ref(false)
// 申请表单：简历文本与简历链接，二选一即可
const applyForm = reactive({ resume_text: '', resume_url: '' })

// 加载职位详情，并回填收藏状态与我的申请记录
async function load() {
  loading.value = true
  try {
    const res = await jobApi.detail(id)
    job.value = res.job
    isFavorite.value = !!res.is_favorite
    myApplication.value = res.my_application
  } catch { /* 加载失败时 job 保持为空，页面显示空态提示 */ } finally { loading.value = false }
}

// 登录校验：未登录时提示并跳登录页（带回跳地址），返回是否已登录，供收藏/申请等操作前调用
function requireLogin() {
  if (!auth.isLoggedIn) {
    ElMessage.warning('请先登录')
    router.push({ path: '/login', query: { redirect: route.fullPath } })
    return false
  }
  return true
}

// 切换收藏（感兴趣）状态，并以后端返回结果为准更新本地标记
async function toggleFav() {
  if (!requireLogin()) return
  const res = await jobApi.toggleFavorite(id)
  isFavorite.value = res.is_favorite
  ElMessage.success(res.msg)
}

// 提交职位申请：校验简历文本/链接至少填一项后提交，成功后用返回的申请记录更新页面状态并关弹窗
// 实时岗位：跳转原文页面投递
function openExternal() {
  if (job.value?.external_url) window.open(job.value.external_url, '_blank')
}

async function submitApply() {
  if (!requireLogin()) return
  if (!applyForm.resume_text.trim() && !applyForm.resume_url.trim()) {
    return ElMessage.warning('请填写简历文本或简历链接')
  }
  applying.value = true
  try {
    myApplication.value = await jobApi.apply(id, { ...applyForm })
    ElMessage.success('申请已提交，可在「我的申请」查看进度')
    applyVisible.value = false
  } finally { applying.value = false }
}

// 页面挂载时加载职位详情
onMounted(load)
</script>

<style scoped>
.head { margin-top: 8px; }
.title { margin: 0 0 10px; }
.tags { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 6px; }
.text { color: #606266; line-height: 1.8; white-space: pre-wrap; }
.actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 16px; }
.remark { margin-top: 14px; }
</style>
