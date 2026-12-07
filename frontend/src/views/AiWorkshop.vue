<!-- 页面用途：AI 编程工坊（独立页）：左侧 CodeMirror 代码编辑器 + 运行沙箱，
     右侧 AI 改码面板——输入指令后 AI 给出修改预览与说明，学生确认后才应用 -->
<template>
  <div class="page">
    <el-alert :type="source === 'llm' ? 'success' : 'warning'" :closable="false" show-icon style="margin-bottom:12px"
      :title="source === 'llm' ? '当前模式：真实大模型（llm）— AI 改码由大模型完成' : '当前模式：规则模拟（rule-mock）— 未配置大模型 Key 时 AI 改码不可用（会如实说明），编辑器与运行沙箱照常工作'" />
    <el-row :gutter="12">
      <el-col :xs="24" :sm="14">
        <el-card>
          <template #header>
            <div class="card-head">
              <span>代码编辑器</span>
              <span>
                <el-select v-model="language" style="width:130px" @change="loadSample">
                  <el-option label="Python" value="Python" />
                  <el-option label="Java" value="Java" />
                  <el-option label="C" value="C" />
                  <el-option label="C++" value="C++" />
                  <el-option label="JavaScript" value="JavaScript" />
                </el-select>
              </span>
            </div>
          </template>
          <div class="snippet-bar">
            <el-button plain @click="newFile">新建代码文件</el-button>
            <el-button type="primary" plain :loading="saving" @click="saveCode">保存代码</el-button>
            <el-select v-model="pickedId" clearable placeholder="我的代码片段" style="width:240px" @change="onPickSnippet">
              <el-option v-for="s in snippets" :key="s.id" :label="`${s.title}（${s.language}）`" :value="s.id" />
            </el-select>
            <el-button v-if="pickedId" type="danger" plain @click="deletePicked">删除片段</el-button>
            <span v-if="currentTitle" class="meta">当前片段：{{ currentTitle }}</span>
          </div>
          <CodeEditor v-model="code" :language="language" />
</el-card>
      </el-col>
      <el-col :xs="24" :sm="10">
        <el-card>
          <template #header>AI 改码助手</template>
          <el-input v-model="instruction" type="textarea" :rows="3" placeholder="告诉 AI 你想怎么改，例如：把循环改成递归写法" />
          <div class="chips">
            <el-tag v-for="p in presets" :key="p" class="chip" effect="plain" @click="instruction = p">{{ p }}</el-tag>
          </div>
          <el-button type="primary" :loading="editing" style="width:100%" @click="askEdit">让 AI 修改</el-button>
          <div v-if="proposal" class="proposal">
            <div class="run-head">
              <el-tag :type="proposal.source === 'llm' ? 'success' : 'warning'">{{ proposal.source === 'llm' ? '大模型修改' : '规则模拟' }}</el-tag>
              <span class="meta" style="margin-left:8px">预览确认后才应用，应用前你的代码不会被动</span>
            </div>
            <p class="explain">{{ proposal.explanation }}</p>
            <CodeEditor :model-value="proposal.code" :language="language" readonly height="300px" />
            <div style="margin-top:10px; text-align:right">
              <el-button @click="proposal = null">放弃</el-button>
              <el-button type="primary" :disabled="proposal.source !== 'llm'" @click="applyEdit">应用到编辑器</el-button>
            </div>
          </div>
        </el-card>
        <el-card style="margin-top:12px">
          <template #header>
            <div class="card-head">
              <span>交互终端</span>
              <span>
                <span class="meta" style="margin-right:8px">{{ termHint }}</span>
                <el-button type="primary" :disabled="termState === 'running'" @click="startTerminal">运行</el-button>
                <el-button :disabled="termState !== 'running'" @click="stopTerminal">停止</el-button>
              </span>
            </div>
          </template>
          <div ref="termHost" class="term-host"></div>
          <div class="meta" style="margin-top:8px">代码先过安全检查再进终端运行；会话最长 120 秒，长时间无输入输出会自动结束。</div>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { aiApi } from '../api'
import { fetchAiMode } from '../utils/aiMode'
import CodeEditor from '../components/CodeEditor.vue'
import { Terminal } from '@xterm/xterm'
import { FitAddon } from '@xterm/addon-fit'
import '@xterm/xterm/css/xterm.css'

// 快捷指令示例（按语言给，点一下填入指令框）：每种语言挑它最典型的改法
const PRESETS = {
  Python: ['给关键步骤加上中文注释', '改成列表推导式的写法', '加上输入校验和异常处理', '把循环改成递归写法'],
  Java: ['给关键步骤加上中文注释', '把循环改成 Stream 写法', '加上输入校验和异常处理', '把重复代码抽成一个方法'],
  C: ['给关键步骤加上中文注释', '改成指针实现的写法', '加上边界检查', '把这段逻辑拆成一个函数'],
  'C++': ['给关键步骤加上中文注释', '改用 STL 容器和算法', '加上边界检查', '把重复代码抽成一个函数'],
  JavaScript: ['给关键步骤加上中文注释', '改成箭头函数和解构的写法', '加上输入校验和异常处理', '把回调改成 async/await']
}
const presets = computed(() => PRESETS[language.value] || PRESETS.Python)

const source = ref('rule-mock')
const language = ref('Python')
const code = ref('')
const instruction = ref('')
const editing = ref(false)
const proposal = ref(null)
// 代码保存：片段列表、当前载入的片段、下拉里选中的片段
const snippets = ref([])
const currentId = ref(null)
const currentTitle = ref('')
const pickedId = ref(null)
const saving = ref(false)
let loadingSnippet = false

// 切换语言时清空编辑器（默认空槽，不预置示例）；从片段载入触发的语言切换不走这里
function loadSample() {
  if (loadingSnippet) return
  code.value = ''
  proposal.value = null
  currentId.value = null
  currentTitle.value = ''
  pickedId.value = null
}

// 新建代码文件：清空编辑器开一个空槽；有未保存代码时先确认，防手滑清掉
async function newFile() {
  if (code.value.trim()) {
    try {
      await ElMessageBox.confirm('当前编辑器里有代码，新建会清掉它；没保存的话先点「保存代码」。', '新建代码文件', {
        confirmButtonText: '还是新建', cancelButtonText: '先不建', type: 'warning'
      })
    } catch { return }
  }
  code.value = ''
  currentId.value = null
  currentTitle.value = ''
  pickedId.value = null
  proposal.value = null
}

// 拉取当前账号保存的片段列表
async function loadSnippets() {
  try { snippets.value = await aiApi.snippets() } catch { snippets.value = [] }
}

// 保存代码：载入过片段就覆盖保存它，没载入过就先问个标题新建
async function saveCode() {
  if (!code.value.trim()) { ElMessage.warning('编辑器里还没有代码'); return }
  saving.value = true
  try {
    if (currentId.value) {
      await aiApi.updateSnippet(currentId.value, { title: currentTitle.value, language: language.value, code: code.value })
      ElMessage.success(`已保存到片段「${currentTitle.value}」`)
    } else {
      const { value } = await ElMessageBox.prompt('给这段代码起个名字', '保存代码', {
        confirmButtonText: '保存', cancelButtonText: '取消',
        inputValue: `${language.value} 代码`, inputPattern: /\S+/, inputErrorMessage: '标题不能为空'
      })
      const created = await aiApi.createSnippet({ title: value.trim(), language: language.value, code: code.value })
      currentId.value = created.id
      currentTitle.value = created.title
      pickedId.value = created.id
      ElMessage.success(`已保存为片段「${created.title}」`)
    }
    loadSnippets()
  } catch { /* 用户取消输入时静默 */ } finally {
    saving.value = false
  }
}

// 从下拉选中片段：载入它的语言与代码（语言切换要绕开示例载入逻辑）
function onPickSnippet(id) {
  const s = snippets.value.find((x) => x.id === id)
  if (!s) return
  loadingSnippet = true
  language.value = s.language
  code.value = s.code
  loadingSnippet = false
  currentId.value = s.id
  currentTitle.value = s.title
  proposal.value = null
}

// 删除下拉里选中的片段
async function deletePicked() {
  const s = snippets.value.find((x) => x.id === pickedId.value)
  if (!s) return
  try {
    await ElMessageBox.confirm(`确定删除片段「${s.title}」吗？删了就找不回来了。`, '删除片段', { type: 'warning' })
  } catch { return }
  await aiApi.deleteSnippet(s.id)
  if (currentId.value === s.id) { currentId.value = null; currentTitle.value = '' }
  pickedId.value = null
  loadSnippets()
  ElMessage.success('已删除')
}

// 让 AI 改码：拿到修改预览与说明，先不应用，等学生确认
async function askEdit() {
  if (!code.value.trim()) { ElMessage.warning('编辑器里还没有代码'); return }
  if (!instruction.value.trim()) { ElMessage.warning('先写一句你想怎么改'); return }
  editing.value = true
  try {
    proposal.value = await aiApi.codeEdit({ code: code.value, language: language.value, instruction: instruction.value.trim() })
    if (proposal.value.source === 'llm') source.value = 'llm'
  } catch {
    ElMessage.error('AI 改码请求失败')
  } finally {
    editing.value = false
  }
}

// 应用修改：把预览代码写进编辑器，并清掉旧的运行结果（代码已经变了）
function applyEdit() {
  code.value = proposal.value.code
  proposal.value = null
  ElMessage.success('已应用到编辑器，可以点「运行代码」验证')
}

// ===== 交互终端（xterm.js + WebSocket，后端 PTY 实时会话） =====
const termHost = ref(null)
const termState = ref('idle') // idle | running | done | blocked | error
let term = null
let fitAddon = null
let ws = null
let resizeObs = null

const termHint = computed(() => ({
  idle: '点「运行」后，在这里和程序实时对话',
  running: '运行中：直接在终端里敲输入，回车确认',
  done: '已结束，可改代码后再次运行',
  blocked: '安全检查未通过，未执行',
  error: '连接或运行出错'
}[termState.value] || ''))

// 懒初始化 xterm：挂到终端容器上，键盘输入转发给后端 PTY
function ensureTerm() {
  if (term) return
  term = new Terminal({
    fontSize: 13.5,
    fontFamily: 'Consolas, Menlo, monospace',
    theme: { background: '#0f172a', foreground: '#e5e7eb' },
    cursorBlink: true
  })
  fitAddon = new FitAddon()
  term.loadAddon(fitAddon)
  term.open(termHost.value)
  fitAddon.fit()
  term.onData((data) => {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'input', data }))
    }
  })
  resizeObs = new ResizeObserver(() => {
    fitAddon?.fit()
    if (ws && ws.readyState === WebSocket.OPEN && term) {
      ws.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }))
    }
  })
  resizeObs.observe(termHost.value)
}

// 开始一次终端会话：连 WebSocket 后先发代码，之后就是实时输入输出
function startTerminal() {
  if (!code.value.trim()) { ElMessage.warning('先写点代码再运行'); return }
  ensureTerm()
  stopTerminal()
  term.clear()
  termState.value = 'running'
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  const token = localStorage.getItem('edu_token') || ''
  ws = new WebSocket(`${proto}://${location.host}/api/ai/terminal?token=${encodeURIComponent(token)}`)
  ws.onopen = () => {
    fitAddon?.fit()
    ws.send(JSON.stringify({ language: language.value, code: code.value }))
    ws.send(JSON.stringify({ type: 'resize', cols: term.cols, rows: term.rows }))
  }
  ws.onmessage = (ev) => {
    let msg
    try { msg = JSON.parse(ev.data) } catch { return }
    if (msg.type === 'output') {
      term.write(msg.data)
    } else if (msg.type === 'blocked') {
      termState.value = 'blocked'
      term.write('\r\n\x1b[31m安全检查未通过，未执行：\x1b[0m\r\n')
      ;(msg.issues || []).forEach((it) => term.write(`\x1b[31m· 第 ${it.line} 行：${it.message}\x1b[0m\r\n`))
    } else if (msg.type === 'compile_error' || msg.type === 'unavailable' || msg.type === 'timeout') {
      termState.value = 'error'
      term.write(`\r\n\x1b[31m${msg.message || msg.type}\x1b[0m\r\n`)
    } else if (msg.type === 'exit') {
      termState.value = 'done'
      term.write(`\r\n\x1b[90m[进程结束，退出码 ${msg.code}]\x1b[0m\r\n`)
    }
  }
  ws.onclose = () => { if (termState.value === 'running') termState.value = 'done' }
  ws.onerror = () => {
    if (termState.value === 'running') {
      termState.value = 'error'
      term.write('\r\n\x1b[31m[终端连接出错]\x1b[0m\r\n')
    }
  }
  term.focus()
}

// 停止会话：关掉 WebSocket，后端随即强杀子进程
function stopTerminal() {
  if (ws) {
    try { ws.close() } catch { /* 已关闭则忽略 */ }
    ws = null
  }
  if (termState.value === 'running') termState.value = 'done'
}

onMounted(() => {
  fetchAiMode().then((m) => { if (m) source.value = m })
  loadSnippets()
  ensureTerm()
})

onBeforeUnmount(() => {
  stopTerminal()
  resizeObs?.disconnect()
  term?.dispose()
})
</script>

<style scoped>
.card-head { display: flex; align-items: center; justify-content: space-between; }
.term-host { height: 300px; background: #0f172a; border-radius: 8px; padding: 6px 2px 6px 8px; }
.term-host :deep(.xterm) { height: 100%; }
.snippet-bar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.chips { margin: 8px 0 10px; display: flex; flex-wrap: wrap; gap: 6px; }
.chip { cursor: pointer; }
.proposal { margin-top: 14px; border-top: 1px dashed #e5e7eb; padding-top: 12px; }
.explain { margin: 4px 0 10px; line-height: 1.7; color: #374151; font-size: 14px; }
.meta { color: #909399; font-size: 13px; }
.run-head { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; margin-bottom: 8px; }
</style>
