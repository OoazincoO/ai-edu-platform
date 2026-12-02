<!-- 页面用途：课程详情页，展示课程信息、讲师、目录与评论，支持收藏、开始学习、付费课程模拟支付下单 -->
<template>
  <div class="page" v-loading="loading">
    <el-button link :icon="ArrowLeft" @click="router.back()">返回</el-button>
    <template v-if="course">
      <el-card class="head">
        <el-row :gutter="16">
          <el-col :xs="24" :sm="16">
            <h2 class="title">{{ course.title }}</h2>
            <div class="tags">
              <el-tag>{{ course.category }}</el-tag>
              <el-tag type="info">{{ course.tech_system || '-' }}</el-tag>
              <el-tag type="info">{{ course.direction || '-' }}</el-tag>
              <el-tag type="warning">{{ course.level || '-' }}</el-tag>
              <el-tag :type="course.is_free ? 'success' : 'danger'">{{ course.is_free ? '免费' : '¥' + course.price }}</el-tag>
              <el-tag v-if="course.status === 0" type="danger">已下架</el-tag>
            </div>
            <el-rate :model-value="course.rating" disabled allow-half show-score :score-template="String(course.rating || 0)" />
            <p class="meta">{{ course.learner_count }} 人在学</p>
            <p class="intro">{{ course.intro || '暂无简介' }}</p>
            <div class="actions">
              <el-button v-if="!learnRecord" type="primary" size="large" @click="startLearning">
                {{ course.is_free ? '开始学习' : '下单并开始学习' }}
              </el-button>
              <el-button v-else type="success" size="large" disabled>已开始学习（进度 {{ learnRecord.progress }}%）</el-button>
              <el-button size="large" :type="isFavorite ? 'warning' : 'default'" @click="toggleFav">
                <el-icon><Star /></el-icon>{{ isFavorite ? '已收藏' : '收藏' }}
              </el-button>
            </div>
          </el-col>
          <el-col :xs="24" :sm="8">
            <el-card shadow="never" class="teacher-card" v-if="teacher">
              <h4>讲师</h4>
              <p class="t-name">{{ teacher.name }} <el-tag size="small">{{ teacher.title || '' }}</el-tag></p>
              <p class="meta">{{ teacher.org || '' }}</p>
              <p class="intro">{{ teacher.bio || '' }}</p>
            </el-card>
          </el-col>
        </el-row>
      </el-card>

      <el-card class="block">
        <h3>课程目录</h3>
        <el-empty v-if="chapters.length === 0" description="暂无目录" />
        <el-table v-else :data="chapters" :show-header="false" style="width:100%">
          <el-table-column prop="sort" label="序" width="50" />
          <el-table-column prop="title" label="章节" />
          <el-table-column prop="duration_minutes" label="时长" width="110">
            <template #default="{ row }">{{ row.duration_minutes }} 分钟</template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card class="block">
        <h3>学员评论</h3>
        <div v-if="auth.isLoggedIn" class="comment-form">
          <el-rate v-model="commentForm.rating" />
          <el-input v-model="commentForm.content" type="textarea" :rows="2" placeholder="说说你的学习感受…" />
          <el-button type="primary" @click="submitComment">发表评论</el-button>
        </div>
        <el-alert v-else type="info" :closable="false" title="登录后可发表评论" />
        <el-empty v-if="comments.length === 0" description="暂无评论" />
        <div v-for="cm in comments" :key="cm.id" class="comment">
          <div class="c-head">
            <b>{{ cm.nickname || ('用户' + cm.user_id) }}</b>
            <el-rate :model-value="cm.rating" disabled size="small" />
            <span class="meta">{{ fmtTime(cm.created_at) }}</span>
          </div>
          <p>{{ cm.content }}</p>
        </div>
      </el-card>

      <el-card class="block">
        <h3>学习社区</h3>
        <p class="intro">在本课程的社区帖子里提问、分享学习心得，和同学一起讨论。</p>
        <div class="actions">
          <el-button type="primary" @click="router.push({ path: '/community', query: { course_id: id } })">查看本课程社区帖子</el-button>
          <el-button @click="router.push({ path: '/community', query: { course_id: id } })">去社区发帖提问</el-button>
        </div>
      </el-card>
    </template>

    <!-- 模拟支付弹窗 -->
    <el-dialog v-model="payVisible" title="模拟支付" width="min(420px, 92vw)">
      <p>课程：{{ course?.title }}</p>
      <p>订单号：{{ pendingOrder?.order_no }}</p>
      <p>应付金额：<b class="price">¥{{ pendingOrder?.amount }}</b></p>
      <p class="meta">演示环境为模拟支付，不会产生真实扣款。</p>
      <template #footer>
        <el-button @click="payVisible = false">稍后支付（去我的订单）</el-button>
        <el-button type="primary" :loading="paying" @click="pay">确认支付</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft } from '@element-plus/icons-vue'
import { courseApi } from '../api'
import { useAuthStore } from '../store/auth'

// 当前路由、路由跳转与登录状态仓库
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
// 路由参数中的课程 ID（字符串转数字）
const id = Number(route.params.id)

// 详情加载状态
const loading = ref(false)
// 课程详情、讲师信息、章节目录与评论列表
const course = ref(null)
const teacher = ref(null)
const chapters = ref([])
const comments = ref([])
// 当前用户是否已收藏本课程、已有的学习记录（有则表示已开始学习）
const isFavorite = ref(false)
const learnRecord = ref(null)
// 发表评论表单：评分与内容
const commentForm = reactive({ rating: 5, content: '' })

// 模拟支付弹窗显隐、支付提交状态与待支付订单
const payVisible = ref(false)
const paying = ref(false)
const pendingOrder = ref(null)

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 加载课程详情，并拆分回填课程、讲师、章节、评论、收藏与学习记录
async function load() {
  loading.value = true
  try {
    const res = await courseApi.detail(id)
    course.value = res.course
    teacher.value = res.teacher
    chapters.value = res.chapters || []
    comments.value = res.comments || []
    isFavorite.value = !!res.is_favorite
    learnRecord.value = res.learn_record
  } finally { loading.value = false }
}

// 登录校验：未登录时提示并跳登录页（带回跳地址），返回是否已登录，供收藏/学习等操作前调用
function requireLogin() {
  if (!auth.isLoggedIn) {
    ElMessage.warning('请先登录')
    router.push({ path: '/login', query: { redirect: route.fullPath } })
    return false
  }
  return true
}

// 切换收藏状态，并以后端返回结果为准更新本地收藏标记
async function toggleFav() {
  if (!requireLogin()) return
  const res = await courseApi.toggleFavorite(id)
  isFavorite.value = res.is_favorite
  ElMessage.success(res.msg)
}

// 开始学习：免费或已购课程直接生成学习记录；付费未购课程返回订单，转入模拟支付弹窗
async function startLearning() {
  if (!requireLogin()) return
  const res = await courseApi.start(id)
  if (res.type === 'learning') {
    learnRecord.value = res.learn_record
    ElMessage.success('已开始学习，去「我的学习」查看进度')
  } else if (res.type === 'order') {
    pendingOrder.value = res.order
    payVisible.value = true
  }
}

// 确认模拟支付：支付待支付订单，成功后关弹窗并重新加载详情以刷新学习状态
async function pay() {
  paying.value = true
  try {
    const res = await courseApi.payOrder(pendingOrder.value.id)
    ElMessage.success(res.msg || '支付成功')
    payVisible.value = false
    await load()
  } finally { paying.value = false }
}

// 发表评论：校验内容非空后提交，重置表单并重新加载以显示新评论
async function submitComment() {
  if (!commentForm.content.trim()) return ElMessage.warning('评论内容不能为空')
  await courseApi.comment(id, { ...commentForm })
  ElMessage.success('评论已发表')
  commentForm.content = ''
  commentForm.rating = 5
  await load()
}

// 页面挂载时加载课程详情
onMounted(load)
</script>

<style scoped>
.head { margin-top: 8px; }
.title { margin: 0 0 10px; }
.tags { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
.meta { color: #909399; font-size: 13px; }
.intro { color: #606266; line-height: 1.7; white-space: pre-wrap; }
.actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
.teacher-card h4 { margin-top: 0; }
.t-name { font-size: 16px; }
.block { margin-top: 14px; }
.block h3 { margin-top: 0; }
.comment-form { display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px; align-items: flex-start; }
.comment { border-top: 1px solid #ebeef5; padding: 10px 0; }
.c-head { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.price { color: #f56c6c; font-size: 18px; }
</style>
