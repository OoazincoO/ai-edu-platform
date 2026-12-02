<!-- 页面用途：社区帖子详情页，展示帖子正文与全部回复，登录后可回复，作者可删除自己的帖子或回复 -->
<template>
  <div class="page" v-loading="loading">
    <el-button link :icon="ArrowLeft" @click="router.push('/community')">返回社区</el-button>
    <template v-if="post">
      <el-card class="block">
        <div class="p-head">
          <h2 class="title">{{ post.title }}</h2>
          <el-tag v-if="post.course_title" type="info" class="course-tag"
            @click="router.push(`/courses/${post.course_id}`)">{{ post.course_title }}</el-tag>
        </div>
        <div class="meta">
          <span>{{ post.nickname || ('用户' + post.user_id) }}</span>
          <span>{{ fmtTime(post.created_at) }}</span>
          <span>共 {{ replies.length }} 条回复</span>
          <el-button v-if="auth.user && post.user_id === auth.user.id" link type="danger" @click="removePost">删除帖子</el-button>
        </div>
        <p class="content">{{ post.content }}</p>
      </el-card>

      <el-card class="block">
        <h3>回复（{{ replies.length }}）</h3>
        <el-empty v-if="replies.length === 0" description="暂无回复，来抢沙发" />
        <div v-for="r in replies" :key="r.id" class="reply">
          <div class="meta">
            <b class="nick">{{ r.nickname || ('用户' + r.user_id) }}</b>
            <span>{{ fmtTime(r.created_at) }}</span>
            <el-button v-if="auth.user && r.user_id === auth.user.id" link type="danger" @click="removeReply(r)">删除</el-button>
          </div>
          <p class="content">{{ r.content }}</p>
        </div>

        <el-divider />
        <template v-if="auth.isLoggedIn">
          <el-input v-model="replyContent" type="textarea" :rows="3" placeholder="写下你的回复…" />
          <el-button type="primary" style="margin-top:10px" :loading="replying" @click="submitReply">发表回复</el-button>
        </template>
        <el-alert v-else type="info" :closable="false" title="登录后可回复" />
      </el-card>
    </template>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeft } from '@element-plus/icons-vue'
import { communityApi } from '../api'
import { useAuthStore } from '../store/auth'

// 当前路由、路由跳转与登录状态仓库
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
// 路由参数中的帖子 ID（字符串转数字）
const id = Number(route.params.id)

// 详情加载状态
const loading = ref(false)
// 帖子正文对象与回复列表
const post = ref(null)
const replies = ref([])
// 回复输入内容与回复提交状态
const replyContent = ref('')
const replying = ref(false)

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 加载帖子详情，拆分回填帖子正文与回复列表
async function load() {
  loading.value = true
  try {
    const res = await communityApi.detail(id)
    post.value = res.post
    replies.value = res.replies
  } finally { loading.value = false }
}

// 发表回复：校验内容非空后提交，清空输入并重新加载详情显示新回复
async function submitReply() {
  if (!replyContent.value.trim()) return ElMessage.warning('回复内容不能为空')
  replying.value = true
  try {
    await communityApi.reply(id, replyContent.value)
    ElMessage.success('回复已发表')
    replyContent.value = ''
    await load()
  } finally { replying.value = false }
}

// 删除整条帖子：二次确认后删除并返回社区列表页
async function removePost() {
  await ElMessageBox.confirm('确认删除这条帖子？其回复也会一并删除。', '提示', { type: 'warning' })
  await communityApi.remove(id)
  ElMessage.success('已删除')
  router.push('/community')
}

// 删除一条回复：二次确认后按该回复的 ID 调社区删除接口，再重新加载详情
async function removeReply(r) {
  await ElMessageBox.confirm('确认删除这条回复？', '提示', { type: 'warning' })
  await communityApi.remove(r.id)
  ElMessage.success('已删除')
  await load()
}

// 页面挂载时加载帖子详情
onMounted(load)
</script>

<style scoped>
.block { margin-top: 10px; }
.block h3 { margin-top: 0; }
.p-head { display: flex; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
.title { margin: 0; flex: 1; min-width: 0; font-size: 20px; line-height: 1.4; }
.course-tag { cursor: pointer; margin-top: 4px; }
.meta { color: #909399; font-size: 13px; display: flex; gap: 14px; align-items: center; flex-wrap: wrap; margin-top: 8px; }
.meta .nick { color: #606266; }
.content { line-height: 1.8; white-space: pre-wrap; word-break: break-word; }
.reply { border-top: 1px solid #ebeef5; padding: 10px 0; }
.reply .content { margin: 6px 0 0; }
</style>
