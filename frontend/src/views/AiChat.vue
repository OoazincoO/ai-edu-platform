<!-- 页面用途：AI 智能答疑，多轮对话问答，可关联课程上下文，左侧可新建会话并切换查看历史会话 -->
<template>
  <div class="page">
    <el-alert :type="source === 'llm' ? 'success' : 'warning'" :closable="false" show-icon style="margin-bottom:12px"
      :title="source === 'llm' ? '当前模式：真实大模型（llm）' : '当前模式：规则模拟（rule-mock）— 未配置大模型 Key 时由后端按课程上下文与关键词规则生成回答，配置 LLM_API_KEY 后自动切换真实大模型'" />
    <el-row :gutter="12">
      <el-col :xs="24" :sm="7">
        <el-card>
          <template #header>历史会话</template>
          <el-button type="primary" style="width:100%;margin-bottom:10px" @click="newSession">+ 新会话</el-button>
          <el-empty v-if="sessions.length === 0" description="暂无历史会话" :image-size="60" />
          <div v-for="s in sessions" :key="s.session_id" class="session-item"
               :class="{ active: s.session_id === sessionId }" @click="openSession(s)">
            <div class="s-title">{{ s.title || '未命名会话' }}</div>
            <div class="s-meta">{{ s.message_count }} 条消息 · {{ fmtTime(s.updated_at) }}</div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="17">
        <el-card>
          <template #header>
            <div class="chat-head">
              <span class="chat-title"><img class="head-avatar" :src="moodSrc" alt="小艾" />小艾 · 智能答疑</span>
              <el-select v-model="courseId" clearable placeholder="选择关联课程（可选）" style="width:260px" @change="newSession">
                <el-option v-for="c in courses" :key="c.id" :label="c.title" :value="c.id" />
              </el-select>
            </div>
          </template>
          <div ref="msgBox" class="msg-box">
            <div v-if="messages.length === 0" class="xiaoai-empty">
              <img class="empty-avatar" src="/xiaoai-idle.webp" alt="小艾" />
              <p class="empty-hi">你好，我是小艾。</p>
              <p class="empty-sub">选一门关联课程，或者直接问我——我会先讲思路，再一步步说清楚。</p>
            </div>
            <div v-for="(m, i) in messages" :key="i" class="msg-row" :class="m.role">
              <img v-if="m.role === 'assistant'" class="msg-avatar" src="/xiaoai-idle.webp" alt="小艾" />
              <el-avatar v-else :size="30">我</el-avatar>
              <div class="bubble">{{ m.content }}
                <el-button v-if="m.role === 'assistant'" link size="small" class="copy-btn" @click="copyAnswer(m.content)">复制</el-button>
              </div>
            </div>
            <div v-if="loading" class="msg-row assistant">
              <img class="msg-avatar" src="/xiaoai-thinking.webp" alt="小艾思考中" />
              <div class="bubble">小艾思考中…</div>
            </div>
          </div>
          <div class="input-row">
            <el-input v-model="question" type="textarea" :rows="2" placeholder="问小艾：例如「什么是梯度下降？」可继续追问「那它和过拟合有什么关系？」"
                      @keydown.enter.exact.prevent="send" />
            <el-button type="primary" :loading="loading" @click="send">发送</el-button>
          </div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { aiApi, courseApi } from '../api'

// 当前路由：从课程详情页跳入时带 course_id 查询参数，进页即预选该课程（审计#9）
const route = useRoute()

// 关联课程下拉选项
const courses = ref([])
// 历史会话列表
const sessions = ref([])
// 当前会话的消息列表（user 提问 / assistant 回答）
const messages = ref([])
// 输入框中的待发送问题（草稿暂存：输入即存 localStorage，页面被刷新/跳走也不会丢，审计#2）
const question = ref(localStorage.getItem('edu_draft_qa') || '')
watch(question, (v) => {
  if (v) localStorage.setItem('edu_draft_qa', v)
  else localStorage.removeItem('edu_draft_qa')
})
// 选中的关联课程 ID，可空（不带课程上下文提问）
const courseId = ref(null)
// 当前会话 ID，新会话时为空，首轮问答后由后端返回并续用以实现多轮上下文
const sessionId = ref(null)
// 提问请求进行中状态
const loading = ref(false)
// 小艾三态头像：idle 待机 / thinking 提问等待中 / talking 答完后短暂讲解，随后自动回待机
const mood = ref('idle')
let moodTimer = null
const moodSrc = computed(() => `/xiaoai-${mood.value}.webp`)
function setMood(m, backMs = 0) {
  mood.value = m
  if (moodTimer) { clearTimeout(moodTimer); moodTimer = null }
  if (backMs) moodTimer = setTimeout(() => { mood.value = 'idle' }, backMs)
}

// 后端回答来源标记：llm 真实大模型 / rule-mock 规则模拟，用于顶部模式提示
const source = ref('rule-mock')
// 消息滚动容器引用，用于发送/回复后自动滚到底部
const msgBox = ref(null)

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 等待 DOM 更新后把消息区滚动到底部，显示最新消息
async function scrollDown() {
  await nextTick()
  if (msgBox.value) msgBox.value.scrollTop = msgBox.value.scrollHeight
}

// 加载历史会话列表
async function loadSessions() { sessions.value = await aiApi.qaSessions() }

// 进页面向后端确认真实 AI 模式（横幅据此显示），避免默认停在 rule-mock 与实际不符
async function loadMode() {
  try {
    const r = await aiApi.mode()
    if (r && r.mode) source.value = r.mode
  } catch { /* 查询失败时保留默认提示，不打扰使用 */ }
}

// 复制一条 AI 回答（审计#14）
async function copyAnswer(text) {
  await navigator.clipboard.writeText(text || '')
  ElMessage.success('回答已复制')
}

// 新建会话：清空当前会话 ID 与消息，下一条提问将开启新会话
function newSession() {
  sessionId.value = null
  messages.value = []
}

// 打开一条历史会话：加载其详情并回填会话 ID、关联课程与全部消息
async function openSession(s) {
  const detail = await aiApi.qaSessionDetail(s.session_id)
  sessionId.value = s.session_id
  courseId.value = detail.course_id
  messages.value = detail.messages
  scrollDown()
}

// 发送问题：先把问题追加到消息区，再带会话 ID 与关联课程请求答疑，成功后追加回答并刷新历史会话列表
async function send() {
  const q = question.value.trim()
  if (!q) return
  messages.value.push({ role: 'user', content: q })
  question.value = ''
  loading.value = true
  setMood('thinking')
  scrollDown()
  try {
    const res = await aiApi.qa({ question: q, course_id: courseId.value, session_id: sessionId.value })
    sessionId.value = res.session_id
    // locked 是付费拦截提示而非生成模式，不拿它刷新顶部模式横幅
    if (res.source === 'llm' || res.source === 'rule-mock') source.value = res.source
    messages.value.push({ role: 'assistant', content: res.answer })
    setMood('talking', 6000)
    await loadSessions()
  } catch (e) {
    ElMessage.error('答疑请求失败')
    setMood('idle')
  } finally {
    loading.value = false
    scrollDown()
  }
}

// 页面挂载时加载关联课程选项与历史会话列表；带 course_id 参数进入时预选该课程
onMounted(async () => {
  loadMode()
  const res = await courseApi.list({ size: 100 })
  courses.value = res.items
  const qCourse = Number(route.query.course_id)
  if (qCourse && courses.value.some((c) => c.id === qCourse)) {
    courseId.value = qCourse
  }
  await loadSessions()
})
</script>

<style scoped>
.chat-head { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
.msg-box { height: 420px; overflow-y: auto; padding: 6px; }
.msg-row { display: flex; gap: 8px; margin-bottom: 12px; }
.msg-row.user { flex-direction: row-reverse; }
.bubble { max-width: 78%; background: #f4f4f5; border-radius: 8px; padding: 9px 12px; white-space: pre-wrap; line-height: 1.6; font-size: 14px; }
.msg-row.user .bubble { background: #409eff; color: #fff; }
.input-row { display: flex; gap: 8px; margin-top: 10px; align-items: flex-end; }
.session-item { padding: 8px 10px; border-radius: 6px; cursor: pointer; }
.session-item:hover, .session-item.active { background: #ecf5ff; }
.s-title { font-size: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.s-meta { font-size: 12px; color: #909399; }

.chat-title { display: inline-flex; align-items: center; gap: 8px; }
.head-avatar { width: 30px; height: 30px; border-radius: 50%; object-fit: cover; background: #eef4fb; }
.msg-avatar { width: 30px; height: 30px; border-radius: 50%; object-fit: cover; background: #eef4fb; flex: none; }
.xiaoai-empty { text-align: center; padding: 34px 12px 26px; }
.empty-avatar { width: 84px; height: 84px; border-radius: 50%; object-fit: cover; background: #eef4fb; }
.empty-hi { font-size: 17px; font-weight: 600; color: #1d1d1f; margin: 12px 0 4px; }
.empty-sub { font-size: 13px; color: #6e6e73; margin: 0; }
</style>
