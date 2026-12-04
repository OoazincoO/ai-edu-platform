<!-- AI 伴学悬浮窗「小艾」：固定在课程页右下角，点开为对话面板；
     复用智能答疑接口 /ai/qa 并带当前课程上下文，回答标注来源（大模型/规则） -->
<template>
  <div class="companion">
    <button v-if="!open" class="fab" @click="openPanel()">
      <img class="fab-avatar" :src="moodSrc" alt="小艾" />
      <span class="fab-label">小艾伴学</span>
    </button>
    <div v-else class="panel">
      <div class="panel-head">
        <div class="panel-head-left">
          <img class="panel-avatar" :src="moodSrc" alt="小艾" />
          <div class="panel-title-wrap">
            <span class="panel-title">小艾 · AI 伴学</span>
            <span class="panel-sub">{{ courseTitle }}</span>
          </div>
        </div>
        <button class="panel-close" @click="open = false">×</button>
      </div>
      <div ref="bodyRef" class="panel-body">
        <div v-for="(m, i) in messages" :key="i" :class="['msg', m.role]">
          <img v-if="m.role === 'ai'" class="msg-avatar" src="/xiaoai-idle.webp" alt="小艾" />
          <div class="msg-main">
            <div class="bubble">{{ m.content }}</div>
            <div v-if="m.source" class="src">{{ m.source === 'llm' ? '大模型回答' : m.source === 'locked' ? '付费课程提示' : '规则回答' }}</div>
          </div>
        </div>
        <div v-if="loading" class="msg ai">
          <img class="msg-avatar" src="/xiaoai-thinking.webp" alt="小艾" />
          <div class="msg-main"><div class="bubble">小艾思考中…</div></div>
        </div>
      </div>
      <div class="chips">
        <button v-for="q in quick" :key="q" class="chip" @click="ask(q)">{{ q }}</button>
      </div>
      <div v-if="auth.isLoggedIn" class="panel-input">
        <input v-model="input" placeholder="问小艾本课的问题…" @keyup.enter="ask()" />
        <button :disabled="loading" @click="ask()">发送</button>
      </div>
      <p v-else class="login-hint">登录后即可向小艾提问，<router-link to="/login">去登录</router-link></p>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { aiApi } from '../api'
import { useAuthStore } from '../store/auth'

// 当前课程上下文：问答会带上 course_id，小艾的回答围绕本课内容
const props = defineProps({
  courseId: { type: Number, required: true },
  courseTitle: { type: String, default: '' }
})
const auth = useAuthStore()

// 小艾的动态状态：idle 待机（眨眼、耳朵轻抖）/ thinking 思考（等回答时）/
// talking 回复（答完后短暂做讲解动作，随后自动回到待机）；三态均为动图
const mood = ref('idle')
const moodSrc = computed(() => `/xiaoai-${mood.value}.webp`)
let moodTimer = null
function setMood(m, backAfterMs) {
  mood.value = m
  if (moodTimer) { clearTimeout(moodTimer); moodTimer = null }
  if (backAfterMs) moodTimer = setTimeout(() => { mood.value = 'idle' }, backAfterMs)
}

// 面板显隐、输入框、消息流、会话 id 与请求状态
const open = ref(false)
const input = ref('')
const loading = ref(false)
const sessionId = ref(null)
const bodyRef = ref(null)
const messages = ref([
  { role: 'ai', content: `你好，我是小艾，你的 AI 伴学。正在陪你学《${props.courseTitle}》，本课的任何问题都可以问我，也可以点下面的快捷问题开始。` }
])
const quick = ['这门课主要讲什么？', '帮我总结本课重点', '给我一个学习安排']

// 打开面板并滚到底部
function openPanel() {
  open.value = true
  scrollBottom()
}

// 消息流滚到底（等 DOM 更新后执行）
async function scrollBottom() {
  await nextTick()
  if (bodyRef.value) bodyRef.value.scrollTop = bodyRef.value.scrollHeight
}

// 发送一条提问：本地先上屏，再调答疑接口拿回答（带来源标记）
async function ask(text) {
  const q = (text ?? input.value).trim()
  if (!q || loading.value) return
  if (!auth.isLoggedIn) { ElMessage.warning('请先登录后再向小艾提问'); return }
  messages.value.push({ role: 'me', content: q })
  input.value = ''
  loading.value = true
  setMood('thinking')
  scrollBottom()
  try {
    const res = await aiApi.qa({ question: q, course_id: props.courseId, session_id: sessionId.value })
    sessionId.value = res.session_id
    messages.value.push({ role: 'ai', content: res.answer, source: res.source })
    setMood('talking', 7000)
  } catch (e) {
    messages.value.push({ role: 'ai', content: '小艾暂时连不上，请稍后再试。' })
    setMood('idle')
  } finally {
    loading.value = false
    scrollBottom()
  }
}

// 供课程页「学习进度推荐」调用：打开面板并直接替学生问一句
function askWith(text) {
  openPanel()
  ask(text)
}
defineExpose({ askWith })
</script>

<style scoped>
.companion { position: fixed; right: 22px; bottom: 22px; z-index: 2100; }
.fab { display: flex; align-items: center; gap: 8px; border: none; cursor: pointer; border-radius: 999px; padding: 8px 16px 8px 8px; background: linear-gradient(120deg, #3730a3, #0ea5e9); color: #fff; box-shadow: 0 8px 22px rgba(55, 48, 163, .38); font-size: 14px; }
.fab:hover { filter: brightness(1.08); }
.fab-avatar { width: 38px; height: 38px; border-radius: 50%; object-fit: cover; object-position: 50% 12%; border: 2px solid rgba(255, 255, 255, .85); background: #fff; flex: none; }
.fab-label { font-weight: 600; letter-spacing: 1px; }
.panel { width: 356px; max-width: calc(100vw - 32px); height: 500px; max-height: calc(100vh - 110px); background: #fff; border-radius: 16px; box-shadow: 0 14px 44px rgba(15, 23, 42, .28); display: flex; flex-direction: column; overflow: hidden; }
.panel-head { background: linear-gradient(120deg, #3730a3, #0ea5e9); color: #fff; padding: 12px 16px; display: flex; align-items: flex-start; justify-content: space-between; }
.panel-head-left { display: flex; gap: 10px; align-items: center; min-width: 0; }
.panel-avatar { width: 40px; height: 40px; border-radius: 50%; object-fit: cover; object-position: 50% 12%; border: 2px solid rgba(255, 255, 255, .8); flex: none; }
.panel-title-wrap { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.panel-title { font-weight: 700; font-size: 15px; }
.panel-sub { font-size: 12px; opacity: .85; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.panel-close { background: transparent; border: none; color: #fff; font-size: 20px; cursor: pointer; line-height: 1; padding: 0 2px; }
.panel-body { flex: 1; overflow-y: auto; padding: 14px; background: #f7f8fc; display: flex; flex-direction: column; gap: 10px; }
.msg { display: flex; max-width: 92%; }
.msg.me { flex-direction: column; align-self: flex-end; align-items: flex-end; }
.msg.ai { flex-direction: row; align-self: flex-start; gap: 8px; }
.msg-main { display: flex; flex-direction: column; min-width: 0; }
.msg.me .msg-main { align-items: flex-end; }
.msg-avatar { width: 30px; height: 30px; border-radius: 50%; object-fit: cover; object-position: 50% 12%; flex: none; border: 1px solid #e5e7eb; background: #fff; }
.bubble { padding: 9px 12px; border-radius: 12px; font-size: 13.5px; line-height: 1.65; white-space: pre-wrap; word-break: break-word; }
.msg.me .bubble { background: #3730a3; color: #fff; border-bottom-right-radius: 4px; }
.msg.ai .bubble { background: #fff; color: #1f2937; border: 1px solid #e5e7eb; border-bottom-left-radius: 4px; }
.src { font-size: 11px; color: #9ca3af; margin-top: 3px; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; padding: 10px 12px 0; }
.chip { border: 1px solid #c7d2fe; background: #eef2ff; color: #3730a3; border-radius: 999px; padding: 4px 10px; font-size: 12px; cursor: pointer; }
.chip:hover { background: #e0e7ff; }
.panel-input { display: flex; gap: 8px; padding: 12px; }
.panel-input input { flex: 1; border: 1px solid #d1d5db; border-radius: 10px; padding: 9px 12px; font-size: 13.5px; outline: none; min-width: 0; }
.panel-input input:focus { border-color: #6366f1; }
.panel-input button { border: none; background: #3730a3; color: #fff; border-radius: 10px; padding: 0 16px; cursor: pointer; font-size: 13.5px; }
.panel-input button:disabled { opacity: .55; cursor: default; }
.login-hint { padding: 0 14px 14px; font-size: 13px; color: #6b7280; margin: 0; }
</style>
