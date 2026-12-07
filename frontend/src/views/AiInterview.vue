<!-- 页面用途：数字人 AI 面试，左侧为 SVG 数字人形象与面试历史，右侧按职位/方向开始 5 题面试、语音或文字作答并生成面试报告 -->
<template>
  <div class="page">
    <el-alert :type="source === 'llm' ? 'success' : 'warning'" :closable="false" show-icon style="margin-bottom:12px"
      :title="source === 'llm' ? '当前模式：真实大模型（llm）出题与评估' : '当前模式：规则模拟（rule-mock）— 按方向题库出题，按关键词覆盖/长度/结构评估；配置 LLM_API_KEY 后可切换真实大模型'" />

    <el-row :gutter="12">
      <!-- 左：数字人形象区（基础层） -->
      <el-col :xs="24" :sm="8">
        <el-card class="human-card">
          <div class="human-wrap" :class="{ speaking }">
            <svg viewBox="0 0 200 210" class="human-svg" aria-label="数字人面试官">
              <ellipse cx="100" cy="196" rx="62" ry="10" class="shadow" />
              <path d="M100 118 c-34 0 -52 22 -56 52 l112 0 c-4 -30 -22 -52 -56 -52z" class="body" />
              <rect x="88" y="98" width="24" height="24" rx="8" class="neck" />
              <circle cx="100" cy="66" r="40" class="face" />
              <path d="M60 62 c-2 -30 18 -44 40 -44 c22 0 42 14 40 44 c-8 -16 -14 -24 -40 -24 c-26 0 -32 8 -40 24z" class="hair" />
              <circle cx="85" cy="64" r="4" class="eye" />
              <circle cx="115" cy="64" r="4" class="eye" />
              <path d="M76 50 q9 -6 18 0" class="brow" />
              <path d="M106 50 q9 -6 18 0" class="brow" />
              <ellipse cx="100" cy="86" rx="9" :ry="speaking ? 6 : 2.2" class="mouth" />
              <circle cx="72" cy="80" r="5" class="blush" />
              <circle cx="128" cy="80" r="5" class="blush" />
            </svg>
            <div class="wave" :class="{ active: speaking }">
              <span v-for="i in 5" :key="i" :style="{ animationDelay: (i * 0.09) + 's' }"></span>
            </div>
          </div>
          <p class="human-name">面试官 · 小智</p>
          <p class="human-note">基础层数字人：CSS/SVG 形象 + 浏览器语音合成朗读，说话时有声波与口型动效。</p>
          <p class="human-note">增强层（付费数字人视频流 API）未接入，见后端 README 的 TODO 说明。</p>
          <el-divider />
          <div class="voice-row">
            <span>语音朗读</span>
            <el-switch v-model="voiceOn" @change="onVoiceToggle" />
            <el-button size="small" :disabled="!currentQuestion || phase !== 'doing'" @click="speakCurrent(true)">重播题目</el-button>
          </div>
          <div v-if="phase === 'doing'" class="progress-box">
            <p>面试进度：第 {{ displayIndex }} / {{ total }} 题</p>
            <el-progress :percentage="progressPct" :stroke-width="10" />
          </div>
        </el-card>

        <el-card style="margin-top:12px">
          <template #header>我的面试历史</template>
          <el-empty v-if="history.length === 0" description="暂无面试记录" :image-size="56" />
          <div v-for="h in history" :key="h.record_id" class="hist-item" @click="openHistory(h)">
            <div class="hist-main">
              <span class="hist-title">{{ h.job_title || (h.direction + '方向') }}</span>
              <span class="hist-time">{{ fmtTime(h.created_at) }}</span>
            </div>
            <el-tag v-if="h.status === '已完成'" type="success">{{ h.score }} 分</el-tag>
            <el-tag v-else type="warning">进行中 · 点击继续</el-tag>
          </div>
        </el-card>
      </el-col>

      <!-- 右：开始 / 面试 / 报告 -->
      <el-col :xs="24" :sm="16">
        <!-- 开始区 -->
        <el-card v-if="phase === 'start'">
          <template #header>开始一场 AI 面试（共 5 题）</template>
          <el-form label-width="92px">
            <el-form-item label="出题方式">
              <el-radio-group v-model="startMode">
                <el-radio-button value="job">按职位</el-radio-button>
                <el-radio-button value="direction">按方向</el-radio-button>
              </el-radio-group>
            </el-form-item>
            <el-form-item v-if="startMode === 'job'" label="选择职位">
              <el-select v-model="selectedJobId" placeholder="选择一个职位，题目将按该职位方向生成" style="width:100%">
                <el-option v-for="j in jobs" :key="j.id" :value="j.id"
                  :label="`${j.title} · ${j.company_name}（${j.category || '通用'}）`" />
              </el-select>
            </el-form-item>
            <el-form-item v-else label="选择方向">
              <el-select v-model="selectedDirection" style="width:100%">
                <el-option v-for="d in directions" :key="d" :value="d" :label="d" />
              </el-select>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" size="large" :loading="starting" @click="startInterview">开始面试</el-button>
              <span class="tip">5 道题：自我介绍 / 基础技术 / 项目经历 / 职位相关 / 综合素质；某题答得太简略时面试官会追问一次。</span>
            </el-form-item>
          </el-form>
        </el-card>

        <!-- 面试区 -->
        <el-card v-if="phase === 'doing' && currentQuestion">
          <template #header>
            <span>第 {{ displayIndex }} 题</span>
            <el-tag style="margin-left:8px">{{ currentQuestion.category }}</el-tag>
            <el-tag v-if="currentQuestion.is_follow_up" type="danger" style="margin-left:6px">追问</el-tag>
          </template>
          <el-alert v-if="lastEvaluation" type="info" :closable="false" style="margin-bottom:12px"
            :title="`上一题得分 ${lastEvaluation.score} 分：${lastEvaluation.comment}`" />
          <p class="question">{{ currentQuestion.question }}</p>
          <el-input v-model="answer" type="textarea" :rows="7" maxlength="2000" show-word-limit
            placeholder="在这里输入你的回答（建议：结论 + 理由/步骤 + 具体例子，200 字左右最佳）" />
          <div class="answer-actions">
            <el-button v-if="recognitionSupported" :type="listening ? 'danger' : 'default'" @click="toggleListen">
              <el-icon><Microphone /></el-icon>{{ listening ? '正在聆听…点击停止' : '语音作答' }}
            </el-button>
            <span v-else class="tip">当前浏览器不支持语音识别，请打字作答</span>
            <span class="spacer"></span>
            <el-button type="primary" size="large" :loading="submitting" @click="submitAnswer">
              {{ currentIndex >= total && !currentQuestion.is_follow_up ? '提交并结束面试' : '提交回答' }}
            </el-button>
          </div>
        </el-card>

        <!-- 结束区 / 报告 -->
        <el-card v-if="phase === 'done' && report">
          <template #header>
            面试报告
            <el-tag type="info" style="margin-left:8px">{{ report.job_title || (report.direction + '方向') }}</el-tag>
            <el-button link type="primary" style="float:right" @click="resetToStart">再来一场</el-button>
          </template>
          <div class="score-row">
            <el-progress type="dashboard" :percentage="report.total_score" :width="150"
              :color="report.total_score >= 70 ? '#67c23a' : report.total_score >= 60 ? '#e6a23c' : '#f56c6c'">
              <template #default="{ percentage }">
                <span class="score-num">{{ percentage }}</span>
                <span class="score-label">总分 · {{ report.level }}</span>
              </template>
            </el-progress>
            <p class="summary">{{ report.summary }}</p>
          </div>
          <el-divider />
          <div v-for="q in report.questions" :key="q.index" class="qa-item">
            <div class="qa-head">
              <b>第 {{ q.index }} 题 · {{ q.category }}</b>
              <el-tag :type="q.score >= 70 ? 'success' : q.score >= 55 ? 'warning' : 'danger'">{{ q.score }} 分</el-tag>
            </div>
            <p class="qa-q">{{ q.question }}</p>
            <p class="qa-a">我的回答：{{ q.answer || '（未作答）' }}</p>
            <p class="qa-c">评语：{{ q.comment }}</p>
          </div>
          <el-divider />
          <h4 style="margin:6px 0">总体建议</h4>
          <ul class="list"><li v-for="(s, i) in report.suggestions" :key="i">{{ s }}</li></ul>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { aiApi, jobApi } from '../api'
import { fetchAiMode } from '../utils/aiMode'

// 当前路由，用于读取从职位详情带入的 job_id 参数
const route = useRoute()

// 可选的面试方向列表（按方向出题时使用）
const directions = ['后端开发', 'AI算法', '数据分析', '云计算', '前端开发', '测试开发', '通用']
// 每场面试固定题数
const total = 5

// 面试阶段：start 待开始 / doing 进行中 / done 已结束看报告
const phase = ref('start') // start / doing / done
// 后端出题评估来源标记：llm 真实大模型 / rule-mock 规则模拟，用于顶部模式提示
const source = ref('rule-mock')
// 可选职位列表（按职位出题时使用）
const jobs = ref([])
// 出题方式：job 按职位 / direction 按方向
const startMode = ref('job')
// 选中的职位 ID 与选中的方向
const selectedJobId = ref(null)
const selectedDirection = ref('后端开发')
// 开始面试请求进行中状态
const starting = ref(false)

// 当前面试会话 ID
const sessionId = ref('')
// 当前题序与当前题目对象
const currentIndex = ref(1)
const currentQuestion = ref(null)
// 当前题的作答文本（按会话草稿暂存：输入即存 localStorage，刷新后续答时可恢复，审计#2/#17）
const answer = ref('')
watch(answer, (v) => {
  if (sessionId.value) localStorage.setItem(`edu_draft_interview_${sessionId.value}`, v)
})
// 提交回答请求进行中状态
const submitting = ref(false)
// 上一题的评估结果（分数与评语），在下一题上方提示
const lastEvaluation = ref(null)
// 面试结束后的完整报告，未结束时为空
const report = ref(null)
// 我的面试历史列表
const history = ref([])

// 是否开启语音朗读、数字人当前是否处于“说话”动效状态
const voiceOn = ref(true)
const speaking = ref(false)
// 说话动效兜底定时器句柄
let speakTimer = null

// 展示题号：优先用题目自带的题序（追问时与当前题序可能不同），否则用当前题序
const displayIndex = computed(() => currentQuestion.value?.index || currentIndex.value)
// 面试进度百分比：按已到达题号占总题数计算
const progressPct = computed(() => Math.round(((displayIndex.value - 1) / total) * 100))

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// ---------- 数字人语音（浏览器 SpeechSynthesis） ----------
// 朗读当前题目：开关关闭且非手动重播时不朗读；有语音合成时用中文语音朗读并驱动口型动效，无合成时只用动效模拟说话
function speakCurrent(manual = false) {
  if (!currentQuestion.value) return
  if (!voiceOn.value && !manual) return
  const text = currentQuestion.value.question
  stopSpeaking()
  if ('speechSynthesis' in window && voiceOn.value) {
    const u = new SpeechSynthesisUtterance(text)
    u.lang = 'zh-CN'
    u.rate = 1
    u.onstart = () => { speaking.value = true }
    u.onend = () => { speaking.value = false }
    u.onerror = () => { speaking.value = false }
    window.speechSynthesis.speak(u)
    // 兜底：部分浏览器不触发 onend，按文本长度估算说话时长控制动效
    speakTimer = setTimeout(() => { speaking.value = false }, Math.min(15000, text.length * 260))
    speaking.value = true
  } else {
    // 无语音合成时用动效模拟“说话”状态
    speaking.value = true
    speakTimer = setTimeout(() => { speaking.value = false }, Math.min(6000, text.length * 160))
  }
}

// 停止朗读：取消浏览器语音合成、清掉兜底定时器并关闭说话动效
function stopSpeaking() {
  if ('speechSynthesis' in window) window.speechSynthesis.cancel()
  if (speakTimer) clearTimeout(speakTimer)
  speaking.value = false
}

// 语音朗读开关变化：关闭时立即停播，开启时立即重播当前题目
function onVoiceToggle(v) {
  if (!v) stopSpeaking()
  else speakCurrent(true)
}

// ---------- 语音识别（可选，webkitSpeechRecognition） ----------
// 浏览器语音识别构造器（标准或 webkit 前缀），不存在则说明当前浏览器不支持语音作答
const SR = window.SpeechRecognition || window.webkitSpeechRecognition
// 当前浏览器是否支持语音识别
const recognitionSupported = !!SR
// 是否正在聆听录入
const listening = ref(false)
// 语音识别实例句柄
let recognition = null

// 切换语音作答：聆听中则停止；否则新建识别实例，把识别出的中文文本追加到回答框
function toggleListen() {
  if (!SR) return
  if (listening.value) {
    recognition?.stop()
    return
  }
  recognition = new SR()
  recognition.lang = 'zh-CN'
  recognition.interimResults = false
  recognition.onresult = (e) => {
    const text = Array.from(e.results).map((r) => r[0].transcript).join('')
    answer.value = (answer.value ? answer.value + '\n' : '') + text
  }
  recognition.onend = () => { listening.value = false }
  recognition.onerror = () => { listening.value = false }
  listening.value = true
  recognition.start()
}

// ---------- 面试流程 ----------
// 加载可选职位；若从职位详情带入 job_id 且该职位在列表中则预选它，否则默认选第一个职位
async function loadJobs() {
  const res = await jobApi.list({ size: 50 })
  jobs.value = res.items || []
  const qJob = Number(route.query.job_id)
  if (qJob && jobs.value.some((j) => j.id === qJob)) {
    startMode.value = 'job'
    selectedJobId.value = qJob
  } else if (jobs.value.length) {
    selectedJobId.value = jobs.value[0].id
  }
}

// 加载我的面试历史列表
async function loadHistory() {
  history.value = await aiApi.interviewHistory()
}

// 开始面试：按职位或方向组装参数请求开场，保存会话与第一题、切到进行中阶段并朗读题目
async function startInterview() {
  const payload = startMode.value === 'job'
    ? { job_id: selectedJobId.value }
    : { direction: selectedDirection.value }
  if (startMode.value === 'job' && !payload.job_id) return ElMessage.warning('请先选择职位')
  starting.value = true
  try {
    const res = await aiApi.interviewStart(payload)
    sessionId.value = res.session_id
    source.value = res.source
    currentIndex.value = res.current_index
    currentQuestion.value = res.question
    lastEvaluation.value = null
    answer.value = ''
    phase.value = 'doing'
    speakCurrent()
  } finally { starting.value = false }
}

// 提交当前题回答：保存本题评估；未结束则进入下一题并朗读，已结束则展示报告、停播并刷新历史
async function submitAnswer() {
  if (!answer.value.trim()) return ElMessage.warning('请先输入回答')
  submitting.value = true
  try {
    const res = await aiApi.interviewAnswer({ session_id: sessionId.value, answer: answer.value })
    localStorage.removeItem(`edu_draft_interview_${sessionId.value}`)
    lastEvaluation.value = res.evaluation
    if (res.evaluation?.source) source.value = res.evaluation.source
    answer.value = ''
    if (res.finished) {
      report.value = res.report
      phase.value = 'done'
      stopSpeaking()
      loadHistory()
    } else {
      currentIndex.value = res.current_index
      currentQuestion.value = res.question
      speakCurrent()
    }
  } finally { submitting.value = false }
}

// 打开一条历史面试：已完成的看报告；进行中的调 state 接口恢复续答（审计#17）
async function openHistory(h) {
  if (h.status !== '已完成') {
    return resumeInterview(h)
  }
  report.value = await aiApi.interviewReport(h.session_id)
  source.value = report.value.source || source.value
  phase.value = 'done'
  stopSpeaking()
}

// 恢复一场进行中的面试：拉后端落库状态回填会话/当前题/上一题评估，并恢复本地草稿
async function resumeInterview(h) {
  const st = await aiApi.interviewState(h.session_id)
  if (!st.question) return ElMessage.info('这场面试状态异常，请重新开始一场')
  sessionId.value = st.session_id
  source.value = st.source || source.value
  currentIndex.value = st.current_index
  currentQuestion.value = st.question
  const last = st.answered?.[st.answered.length - 1]
  lastEvaluation.value = last ? { score: last.score, comment: last.comment } : null
  answer.value = localStorage.getItem(`edu_draft_interview_${st.session_id}`) || ''
  report.value = null
  phase.value = 'doing'
  ElMessage.success(`已恢复面试，从第 ${st.current_index} 题继续`)
  speakCurrent()
}

// 再来一场：重置阶段与报告、当前题和上一题评估，并停止朗读
function resetToStart() {
  phase.value = 'start'
  report.value = null
  currentQuestion.value = null
  lastEvaluation.value = null
  stopSpeaking()
}

// 页面挂载时加载职位列表与面试历史
onMounted(() => { fetchAiMode().then((m) => { if (m) source.value = m }); loadJobs(); loadHistory() })
// 页面卸载时停止朗读，避免离开页面后仍在播报
onBeforeUnmount(stopSpeaking)
</script>

<style scoped>
.human-card { text-align: center; }
.human-wrap { position: relative; padding-top: 6px; }
.human-svg { width: 150px; height: 158px; }
.human-svg .face { fill: #ffe0bd; }
.human-svg .hair { fill: #4a3728; }
.human-svg .neck { fill: #f2c99a; }
.human-svg .body { fill: #409eff; }
.human-svg .eye { fill: #303133; }
.human-svg .brow { fill: none; stroke: #4a3728; stroke-width: 2.4; stroke-linecap: round; }
.human-svg .mouth { fill: #b3543f; transition: ry 0.15s; }
.human-svg .blush { fill: #ffb59d; opacity: 0.55; }
.human-svg .shadow { fill: #ebeef5; }
.human-wrap.speaking .human-svg { animation: bob 0.9s ease-in-out infinite; }
@keyframes bob { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-3px); } }
.wave { display: flex; gap: 4px; justify-content: center; align-items: flex-end; height: 22px; margin-top: 2px; }
.wave span { width: 5px; height: 5px; border-radius: 3px; background: #c0c4cc; }
.wave.active span { background: #409eff; animation: wavebar 0.55s ease-in-out infinite alternate; }
@keyframes wavebar { from { height: 5px; } to { height: 20px; } }
.human-name { font-weight: 600; margin: 6px 0 2px; }
.human-note { color: #909399; font-size: 12px; line-height: 1.6; margin: 2px 0; }
.voice-row { display: flex; align-items: center; gap: 10px; justify-content: center; font-size: 13px; }
.progress-box { margin-top: 12px; text-align: left; font-size: 13px; color: #606266; }
.hist-item { display: flex; justify-content: space-between; align-items: center; gap: 8px; padding: 8px 4px; border-bottom: 1px solid #ebeef5; cursor: pointer; }
.hist-item:hover { background: #f5f7fa; }
.hist-main { display: flex; flex-direction: column; text-align: left; }
.hist-title { font-size: 13px; font-weight: 600; }
.hist-time { font-size: 12px; color: #909399; }
.question { font-size: 17px; line-height: 1.8; font-weight: 600; margin: 4px 0 14px; }
.answer-actions { display: flex; align-items: center; gap: 10px; margin-top: 12px; flex-wrap: wrap; }
.spacer { flex: 1; }
.tip { color: #909399; font-size: 12px; margin-left: 8px; line-height: 1.6; }
.score-row { display: flex; gap: 18px; align-items: center; flex-wrap: wrap; }
.score-num { display: block; font-size: 34px; font-weight: 700; }
.score-label { display: block; font-size: 12px; color: #909399; margin-top: 4px; }
.summary { flex: 1; min-width: 220px; line-height: 1.8; margin: 0; }
.qa-item { padding: 8px 0; border-bottom: 1px dashed #ebeef5; }
.qa-head { display: flex; justify-content: space-between; align-items: center; }
.qa-q { line-height: 1.7; margin: 6px 0 2px; }
.qa-a { color: #606266; line-height: 1.7; margin: 2px 0; white-space: pre-wrap; }
.qa-c { color: #e6a23c; line-height: 1.7; margin: 2px 0; }
.list { margin: 0; padding-left: 20px; line-height: 1.9; font-size: 14px; }
</style>
