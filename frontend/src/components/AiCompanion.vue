<!-- AI 伴学悬浮窗「小艾」：全局挂载于主布局右下角，默认收起为头像按钮，
     点开为对话面板；复用智能答疑接口 /ai/qa，课程上下文由布局按路由推导
     传入（有课程时围绕本课答疑，无课程时走通用模式），回答标注来源 -->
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
            <span class="panel-sub">{{ titleText || '通用伴学模式' }}</span>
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
        <input v-model="input" :placeholder="courseId ? '问小艾本课的问题…' : '问小艾学习上的问题…'" @keyup.enter="ask()" />
        <button :disabled="loading" @click="ask()">发送</button>
      </div>
      <p v-else class="login-hint">登录后即可向小艾提问，<router-link to="/login">去登录</router-link></p>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { aiApi, courseApi } from '../api'
import { useAuthStore } from '../store/auth'
import { onCompanionAsk } from '../utils/companionBus'

// 课程上下文：由布局按路由推导传入；courseId 为空即通用模式（问答不带
// course_id，后端走通用答疑）；courseTitle 可由父级直接给，未给且有课
// 程 id 时组件按 id 拉课程详情补齐标题
const props = defineProps({
  courseId: { type: Number, default: null },
  courseTitle: { type: String, default: '' }
})
const auth = useAuthStore()

// 展示标题：优先父级传入，其次按课程 id 拉取，都没有则为空走通用文案
const fetchedTitle = ref('')
const titleText = computed(() => props.courseTitle || fetchedTitle.value)
async function loadTitle() {
  fetchedTitle.value = ''
  if (!props.courseId || props.courseTitle) return
  try { const c = await courseApi.detail(props.courseId); fetchedTitle.value = c?.title || '' } catch { /* 标题拉取失败不影响问答 */ }
}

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
// 开场白与快捷问题按模式区分：课程模式围绕本课，通用模式围绕学习本身
function greeting() {
  return props.courseId
    ? `你好，我是小艾，你的 AI 伴学。正在陪你学《${titleText.value || '这门课'}》，本课的任何问题都可以问我，也可以点下面的快捷问题开始。`
    : '你好，我是小艾，你的 AI 伴学。课程选择、学习安排、学习报告，任何学习上的问题都可以问我，也可以点下面的快捷问题开始。'
}
const messages = ref([{ role: 'ai', content: greeting() }])
const quick = computed(() => props.courseId
  ? ['这门课主要讲什么？', '帮我总结本课重点', '给我一个学习安排']
  : ['帮我推荐一门适合入门的课', '给我一个学习安排', '怎么查看我的学习报告？'])

// 上下文切换（换课程、或从课程页离开到通用页）：重置会话与消息流，
// 避免把上一门课的上下文带进新场景；标题随后异步补齐再刷新开场白
watch(() => props.courseId, async () => {
  sessionId.value = null
  messages.value = [{ role: 'ai', content: greeting() }]
  await loadTitle()
  if (titleText.value) messages.value = [{ role: 'ai', content: greeting() }]
})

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

// 供业务页面调用：打开面板并直接替学生问一句（全局化后课程页经
// companionBus 事件触发，本方法仍保留供 ref 直接调用）
function askWith(text) {
  openPanel()
  ask(text)
}
defineExpose({ askWith })

// 挂载时补齐课程标题并订阅全局提问事件；卸载时取消订阅防重复触发
onMounted(async () => {
  await loadTitle()
  if (titleText.value && messages.value.length === 1) messages.value = [{ role: 'ai', content: greeting() }]
})
const offAsk = onCompanionAsk((text) => askWith(text))
onUnmounted(() => { offAsk() })
</script>

<style scoped>
.companion { position: fixed; right: 22px; bottom: 22px; z-index: 2100; }
.fab { display: flex; align-items: center; gap: 8px; border: none; cursor: pointer; border-radius: 999px; padding: 8px 16px 8px 8px; background: #0071e3; color: #fff; box-shadow: 0 8px 22px rgba(0, 113, 227, .35); font-size: 14px; }
.fab:hover { filter: brightness(1.08); }
.fab-avatar { width: 38px; height: 38px; border-radius: 50%; object-fit: cover; object-position: 50% 12%; border: 2px solid rgba(255, 255, 255, .85); background: #fff; flex: none; }
.fab-label { font-weight: 600; letter-spacing: 1px; }
.panel { width: 356px; max-width: calc(100vw - 32px); height: 500px; max-height: calc(100vh - 110px); background: var(--app-card); border: 1px solid var(--app-border-light); border-radius: 16px; box-shadow: var(--app-shadow-pop); display: flex; flex-direction: column; overflow: hidden; }
.panel-head { background: #0071e3; color: #fff; padding: 12px 16px; display: flex; align-items: flex-start; justify-content: space-between; }
.panel-head-left { display: flex; gap: 10px; align-items: center; min-width: 0; }
.panel-avatar { width: 40px; height: 40px; border-radius: 50%; object-fit: cover; object-position: 50% 12%; border: 2px solid rgba(255, 255, 255, .8); flex: none; }
.panel-title-wrap { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.panel-title { font-weight: 700; font-size: 15px; }
.panel-sub { font-size: 12px; opacity: .85; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.panel-close { background: transparent; border: none; color: #fff; font-size: 20px; cursor: pointer; line-height: 1; padding: 0 2px; }
.panel-body { flex: 1; overflow-y: auto; padding: 14px; background: var(--app-bg); display: flex; flex-direction: column; gap: 10px; }
.msg { display: flex; max-width: 92%; }
.msg.me { flex-direction: column; align-self: flex-end; align-items: flex-end; }
.msg.ai { flex-direction: row; align-self: flex-start; gap: 8px; }
.msg-main { display: flex; flex-direction: column; min-width: 0; }
.msg.me .msg-main { align-items: flex-end; }
.msg-avatar { width: 30px; height: 30px; border-radius: 50%; object-fit: cover; object-position: 50% 12%; flex: none; border: 1px solid var(--app-border-light); background: var(--app-card); }
.bubble { padding: 9px 12px; border-radius: 12px; font-size: 13.5px; line-height: 1.65; white-space: pre-wrap; word-break: break-word; }
.msg.me .bubble { background: #0071e3; color: #fff; border-bottom-right-radius: 4px; }
.msg.ai .bubble { background: var(--app-card); color: var(--app-text); border: 1px solid var(--app-border-light); border-bottom-left-radius: 4px; }
.src { font-size: 11px; color: var(--app-text-faint); margin-top: 3px; }
.chips { display: flex; gap: 6px; flex-wrap: wrap; padding: 10px 12px 0; }
.chip { border: 1px solid var(--app-border); background: var(--app-subtle-bg); color: var(--app-primary-text); border-radius: 999px; padding: 4px 10px; font-size: 12px; cursor: pointer; }
.chip:hover { background: rgba(0, 113, 227, 0.1); }
.panel-input { display: flex; gap: 8px; padding: 12px; }
.panel-input input { flex: 1; border: 1px solid var(--app-border); border-radius: 10px; padding: 9px 12px; font-size: 13.5px; outline: none; min-width: 0; background: var(--app-card); color: var(--app-text); }
.panel-input input:focus { border-color: #0071e3; }
.panel-input button { border: none; background: #0071e3; color: #fff; border-radius: 999px; padding: 0 16px; cursor: pointer; font-size: 13.5px; }
.panel-input button:disabled { opacity: .55; cursor: default; }
.login-hint { padding: 0 14px 14px; font-size: 13px; color: var(--app-text-muted); margin: 0; }
</style>
