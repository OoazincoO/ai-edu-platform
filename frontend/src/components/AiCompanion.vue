<!-- AI 伴学悬浮窗「小艾」：全局挂载于主布局右下角，默认收起为头像按钮，
     点开为对话面板；复用智能答疑接口 /ai/qa，课程上下文由布局按路由推导
     传入（有课程时围绕本课答疑，无课程时走通用模式），回答标注来源 -->
<template>
  <div class="companion">
    <!-- 悬浮球：可拖动（1:1 跟手），松手一律弹簧滑回右下角原位，
         不吃释放速度、不停在别处（用户拍板规格）；轻点打开面板 -->
    <button v-if="!open" ref="fabRef" class="fab" :style="fabStyle"
      @pointerdown="onFabDown" @pointermove="onFabMove" @pointerup="onFabUp"
      @pointercancel="onFabUp" @click="onFabClick">
      <img class="fab-avatar" :src="moodSrc" alt="小艾" draggable="false" />
      <span class="fab-label">小艾伴学</span>
    </button>
    <!-- 对话面板：弹簧抽屉右进右出，标题栏/左缘可拖拽关闭 -->
    <div v-else ref="panelRef" class="panel" :style="{ transform: `translateX(${panelX}px)` }">
      <div class="panel-grab" @pointerdown="onPanelDown" @pointermove="onPanelMove"
        @pointerup="onPanelUp" @pointercancel="onPanelUp"></div>
      <div class="panel-head" @pointerdown="onPanelDown" @pointermove="onPanelMove"
        @pointerup="onPanelUp" @pointercancel="onPanelUp">
        <div class="panel-head-left">
          <img class="panel-avatar" :src="moodSrc" alt="小艾" />
          <div class="panel-title-wrap">
            <span class="panel-title">小艾 · AI 伴学</span>
            <span class="panel-sub">{{ titleText || '通用伴学模式' }}</span>
          </div>
        </div>
        <button class="panel-close" @click="closePanel()">×</button>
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
import { Spring, project, rubberband } from '../utils/spring'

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

// ===== 手感层（apple-design）：悬浮球拖拽回位 + 面板弹簧抽屉 =====
const fabRef = ref(null)
const panelRef = ref(null)
// 悬浮球相对右下角原位的偏移（transform 位移，布局位置不动）
const fabOffset = ref({ x: 0, y: 0 })
const fabStyle = computed(() => ({
  transform: `translate(${fabOffset.value.x}px, ${fabOffset.value.y}px)`
}))
// 面板水平位移：0=完全打开，面板宽+30=完全滑出右缘
const panelX = ref(0)
let panelWidth = 356

const fabSpringX = new Spring(0).set(1, 0.4)
const fabSpringY = new Spring(0).set(1, 0.4)
fabSpringX.onUpdate = (x) => { fabOffset.value = { ...fabOffset.value, x } }
fabSpringY.onUpdate = (y) => { fabOffset.value = { ...fabOffset.value, y } }
const panelSpring = new Spring(0).set(0.8, 0.34)
panelSpring.onUpdate = (x) => { panelX.value = x }

// 悬浮球手势：按下抓住（打断回位弹簧，从当前画面位置接续，skill §3），
// 1:1 跟手且尊重抓取点；位移小于阈值视为轻点打开面板；
// 拖过阈值松手后完全忽略释放速度，ζ=1 弹簧滑回右下角原位、不回弹
let fabGesture = null
function onFabDown(e) {
  fabSpringX.stop(); fabSpringY.stop()
  fabGesture = {
    id: e.pointerId, startX: e.clientX, startY: e.clientY,
    baseX: fabOffset.value.x, baseY: fabOffset.value.y, dragged: false
  }
  fabRef.value?.setPointerCapture(e.pointerId)
}
function onFabMove(e) {
  if (!fabGesture || e.pointerId !== fabGesture.id) return
  const dx = e.clientX - fabGesture.startX
  const dy = e.clientY - fabGesture.startY
  if (Math.hypot(dx, dy) > 6) fabGesture.dragged = true
  if (fabGesture.dragged) {
    fabOffset.value = { x: fabGesture.baseX + dx, y: fabGesture.baseY + dy }
  }
}
function onFabUp(e) {
  if (!fabGesture || e.pointerId !== fabGesture.id) return
  const dragged = fabGesture.dragged
  fabGesture = null
  if (!dragged) { openPanel(); return }
  // 回右下角：初速度归零，甩多快都不飞
  fabSpringX.x = fabOffset.value.x; fabSpringX.to(0, 0)
  fabSpringY.x = fabOffset.value.y; fabSpringY.to(0, 0)
}
// 键盘 Enter/空格触发的 click（detail=0）同样打开面板；指针 click 已在 pointerup 处理
function onFabClick(e) {
  if (e.detail === 0) openPanel()
}

// 打开面板：从右缘弹簧滑入（ζ=0.8、response=0.34），并滚到底部
async function openPanel() {
  if (open.value) { scrollBottom(); return }
  open.value = true
  await nextTick()
  panelWidth = panelRef.value?.offsetWidth || 356
  panelSpring.stop()
  panelSpring.x = panelWidth + 30
  panelX.value = panelSpring.x
  panelSpring.onRest = null
  panelSpring.to(0, 0)
  scrollBottom()
}

// 关闭面板：沿原路弹簧滑出右缘（进出同路，skill §7），落位后恢复悬浮球
function closePanel(velocity = 0) {
  panelSpring.onRest = () => { open.value = false; panelX.value = 0 }
  panelSpring.x = panelX.value
  panelSpring.to(panelWidth + 30, velocity)
}

// 面板拖拽关闭：标题栏/左缘抓住 1:1 跟手，向左越界橡皮筋阻力（skill §9），
// 松手按惯性投影落点决定开/关并交接速度（skill §5/§6）
let panelGesture = null
function onPanelDown(e) {
  if (e.target.closest('.panel-close')) return
  panelSpring.stop()
  panelGesture = {
    id: e.pointerId, startX: e.clientX, baseX: panelX.value,
    history: [{ x: e.clientX, t: performance.now() }]
  }
  e.currentTarget.setPointerCapture(e.pointerId)
}
function onPanelMove(e) {
  if (!panelGesture || e.pointerId !== panelGesture.id) return
  const raw = panelGesture.baseX + (e.clientX - panelGesture.startX)
  panelX.value = raw < 0 ? -rubberband(-raw, panelWidth) : raw
  panelGesture.history.push({ x: e.clientX, t: performance.now() })
  if (panelGesture.history.length > 6) panelGesture.history.shift()
}
function onPanelUp(e) {
  if (!panelGesture || e.pointerId !== panelGesture.id) return
  const h = panelGesture.history
  panelGesture = null
  const dt = (h[h.length - 1].t - h[0].t) / 1000
  const velocity = dt > 0 ? (h[h.length - 1].x - h[0].x) / dt : 0
  const projected = panelX.value + project(velocity)
  if (projected > panelWidth * 0.4) closePanel(velocity)
  else {
    panelSpring.onRest = null
    panelSpring.x = panelX.value
    panelSpring.to(0, velocity)
  }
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
onUnmounted(() => {
  offAsk()
  fabSpringX.stop(); fabSpringY.stop(); panelSpring.stop()
})
</script>

<style scoped>
.companion { position: fixed; right: 22px; bottom: 22px; z-index: 2100; }
.fab { display: flex; align-items: center; gap: 8px; border: none; cursor: grab; border-radius: 999px; padding: 8px 16px 8px 8px; background: #0071e3; color: #fff; box-shadow: 0 8px 22px rgba(0, 113, 227, .35); font-size: 14px; touch-action: none; user-select: none; -webkit-user-select: none; }
.fab:active { cursor: grabbing; }
.fab:hover { filter: brightness(1.08); }
.fab-avatar { width: 38px; height: 38px; border-radius: 50%; object-fit: cover; object-position: 50% 12%; border: 2px solid rgba(255, 255, 255, .85); background: #fff; flex: none; }
.fab-label { font-weight: 600; letter-spacing: 1px; }
.panel { position: relative; width: 356px; max-width: calc(100vw - 32px); height: 500px; max-height: calc(100vh - 110px); background: var(--app-card); border: 1px solid var(--app-border-light); border-radius: 16px; box-shadow: var(--app-shadow-pop); display: flex; flex-direction: column; overflow: hidden; will-change: transform; }
/* 左缘拖拽把手：抓住可把面板拖出关闭（标题栏同样可拖） */
.panel-grab { position: absolute; left: 0; top: 0; bottom: 0; width: 10px; z-index: 2; cursor: grab; touch-action: none; }
.panel-head { background: #0071e3; color: #fff; padding: 12px 16px; display: flex; align-items: flex-start; justify-content: space-between; cursor: grab; touch-action: none; user-select: none; -webkit-user-select: none; }
.panel-head:active { cursor: grabbing; }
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
