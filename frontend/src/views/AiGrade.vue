<!-- 页面用途：AI 作业批改（2026-12-04 按角色拆分）：学生用批改工具自查并回看自己的历史；教师/管理员不显示自查工具，只查看学生批改记录与详情 -->
<template>
  <div class="page">
    <el-alert :type="source === 'llm' ? 'success' : 'warning'" :closable="false" show-icon style="margin-bottom:12px"
      :title="source === 'llm' ? '当前模式：真实大模型（llm）' : '当前模式：规则模拟（rule-mock）— 用语法编译检查 + AST 结构分析 + 规范规则打分，配置 LLM_API_KEY 后可切换真实大模型批改'" />
    <el-row :gutter="12">
      <el-col v-if="!auth.canManage" :xs="24" :sm="13">
        <el-card>
          <template #header>提交作业</template>
          <el-form label-width="80px">
            <el-form-item label="题目描述">
              <el-input v-model="form.problem" type="textarea" :rows="3" placeholder="粘贴编程题目要求" />
            </el-form-item>
            <el-form-item label="语言">
              <el-select v-model="form.language" style="width:140px">
                <el-option label="Python" value="Python" />
                <el-option label="Java" value="Java" />
                <el-option label="C" value="C" />
                <el-option label="C++" value="C++" />
                <el-option label="JavaScript" value="JavaScript" />
              </el-select>
            </el-form-item>
            <el-form-item label="关联课程">
              <el-select v-model="form.course_id" clearable placeholder="可选：关联后教师可在课程下查看" style="width:100%">
                <el-option v-for="c in courses" :key="c.id" :label="c.title" :value="c.id" />
              </el-select>
            </el-form-item>
            <el-form-item label="代码">
              <el-input v-model="form.code" type="textarea" :rows="12" class="code-input" placeholder="粘贴代码，或用下方按钮上传 .py/.txt 文件" />
            </el-form-item>
            <el-form-item>
              <el-upload action="" :auto-upload="false" :show-file-list="false" accept=".py,.txt" :on-change="onFile">
                <el-button>上传 .py / .txt 文件</el-button>
              </el-upload>
              <span v-if="fileName" class="meta" style="margin-left:8px">已读取：{{ fileName }}</span>
              <el-select v-model="snippetPick" placeholder="从编程工坊导入" style="width:210px; margin-left:12px" @change="importSnippet">
                <el-option v-for="s in snippets" :key="s.id" :label="`${s.title}（${s.language}）`" :value="s.id" />
              </el-select>
              <el-button :loading="running" style="margin-left:12px" @click="runCode">运行代码</el-button>
              <el-button type="primary" :loading="loading" style="margin-left:12px" @click="submit">开始批改</el-button>
            </el-form-item>
          </el-form>
          <div v-if="runResult" class="run-box">
            <div class="run-head">
              <el-tag :type="runResult.status === 'ok' ? 'success' : runResult.status === 'blocked' ? 'danger' : 'warning'">{{ runStatusText }}</el-tag>
              <span class="meta" style="margin-left:8px">耗时 {{ runResult.duration_ms }} ms</span>
              <span class="meta" style="margin-left:8px">代码先过安全检查（Python 为 AST 静态扫描，其他语言为危险模式扫描），通过后在沙箱中编译运行，超时、输出与资源均受限</span>
            </div>
            <ul v-if="runResult.status === 'blocked'" class="run-issues">
              <li v-for="(it, i) in runResult.issues" :key="i">第 {{ it.line }} 行：{{ it.message }}</li>
            </ul>
            <pre v-if="runResult.stdout" class="run-out">{{ runResult.stdout }}</pre>
            <pre v-if="runResult.stderr" class="run-err">{{ runResult.stderr }}</pre>
            <div v-if="runResult.status === 'ok' && !runResult.stdout" class="meta">（程序运行结束，没有输出）</div>
          </div>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="auth.canManage ? 24 : 11">
        <el-card v-if="result">
          <template #header>批改结果</template>
          <div class="score-row">
            <el-progress type="dashboard" :percentage="result.total" :color="scoreColor" :width="130">
              <template #default>总分 {{ result.total }}</template>
            </el-progress>
            <div class="dims">
              <div v-for="(v, k) in result.dimensions" :key="k" class="dim-row">
                <span class="dim-name">{{ dimName(k) }}</span>
                <el-progress :percentage="v" :stroke-width="12" style="flex:1" />
                <span>{{ v }}</span>
              </div>
              <p class="meta">{{ result.comment }}</p>
            </div>
          </div>
          <h4>问题列表</h4>
          <ul class="list"><li v-for="(it, i) in result.issues" :key="i">{{ it }}</li></ul>
          <h4>修改建议</h4>
          <ul class="list"><li v-for="(it, i) in result.suggestions" :key="i">{{ it }}</li></ul>
          <h4>参考优化代码 <el-button size="small" link type="primary" @click="copyText(result.optimized_code)">复制代码</el-button></h4>
          <pre class="code-block">{{ result.optimized_code }}</pre>
          <el-button size="small" @click="copyResult">复制完整批改结果</el-button>
        </el-card>
        <el-card v-else><el-empty :description="auth.canManage ? '点击下方任意一条学生批改记录，这里显示批改详情' : '提交代码后这里显示评分与建议'" /></el-card>
      </el-col>
    </el-row>

    <el-card v-if="!auth.canManage" style="margin-top:12px">
      <template #header>我的批改历史（点击可回看结果）</template>
      <el-empty v-if="history.length === 0" description="暂无批改记录" :image-size="56" />
      <div v-for="h in history" :key="h.id" class="hist-item" @click="viewHistory(h)">
        <span class="hist-problem">{{ (h.problem || '').slice(0, 42) }}</span>
        <span class="meta">{{ h.course_title || '未关联课程' }} · {{ fmtTime(h.created_at) }}</span>
        <el-tag size="small" :type="h.source === 'llm' ? 'success' : 'info'">{{ h.source }}</el-tag>
        <el-tag size="small" :type="h.total >= 85 ? 'success' : h.total >= 60 ? 'warning' : 'danger'">{{ h.total }} 分</el-tag>
      </div>
    </el-card>

    <el-card v-if="auth.canManage" style="margin-top:12px">
      <template #header>学生批改记录（{{ auth.isAdmin ? '全部课程' : '我名下课程' }}）</template>
      <el-empty v-if="records.length === 0" description="暂无学生批改记录" :image-size="56" />
      <div v-for="r in records" :key="r.id" class="hist-item" @click="viewHistory(r)">
        <span class="hist-problem">{{ r.nickname || ('用户' + r.user_id) }}：{{ (r.problem || '').slice(0, 34) }}</span>
        <span class="meta">{{ r.course_title || '未关联课程' }} · {{ fmtTime(r.created_at) }}</span>
        <el-tag size="small" :type="r.total >= 85 ? 'success' : r.total >= 60 ? 'warning' : 'danger'">{{ r.total }} 分</el-tag>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { aiApi, courseApi } from '../api'
import { useAuthStore } from '../store/auth'
import { fetchAiMode } from '../utils/aiMode'

// 登录状态：教师/管理员额外能看学生批改记录区
const auth = useAuthStore()
// 批改提交表单：题目描述（默认预填两数之和示例题）、待批改代码、语言与可选关联课程
const form = reactive({
  problem: '两数之和：给定整数数组 nums 和目标值 target，返回和为 target 的两个元素的下标。',
  code: '',
  language: 'Python',
  course_id: null
})
// 关联课程下拉选项
const courses = ref([])
// 从编程工坊导入：当前账号在工坊里保存的代码片段与下拉选中项
const snippets = ref([])
const snippetPick = ref(null)

// 选中工坊片段后把代码与语言带进批改表单（语言跟着片段走，省得再手选）
function importSnippet(id) {
  const s = snippets.value.find((x) => x.id === id)
  if (!s) return
  form.code = s.code
  form.language = s.language
  fileName.value = ''
  runResult.value = null
  ElMessage.success(`已导入工坊片段「${s.title}」`)
}
// 我的批改历史与（教师/管理员可见的）学生批改记录
const history = ref([])
const records = ref([])

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }
// 内嵌运行环境：运行状态与最近一次运行结果（blocked/ok/error/timeout）
const running = ref(false)
const runResult = ref(null)
const runStatusText = computed(() => ({
  blocked: '安全检查未通过，未执行',
  ok: '运行成功',
  error: '运行出错',
  timeout: '运行超时（已强制停止）',
  compile_error: '编译失败',
  unavailable: '该语言环境未在服务器安装'
}[runResult.value?.status] || ''))

// 运行代码：把表单里的代码发给后端，先过安全检查再在沙箱里执行，输出实时回显
async function runCode() {
  if (!form.code.trim()) { ElMessage.warning('先写点代码再运行'); return }
  running.value = true
  runResult.value = null
  try {
    runResult.value = await aiApi.runCode(form.code, form.language)
  } catch {
    ElMessage.error('运行请求失败')
  } finally {
    running.value = false
  }
}

// 批改结果：总分、维度分、评语、问题、建议与参考代码，未提交时为空
const result = ref(null)
// 批改请求进行中状态
const loading = ref(false)
// 后端批改来源标记：llm 真实大模型 / rule-mock 规则模拟，用于顶部模式提示
const source = ref('rule-mock')
// 已上传读取的文件名，用于在页面上提示已读取的文件
const fileName = ref('')

// 总分仪表盘颜色：85 分及以上绿色、60 分及以上橙色、以下红色
const scoreColor = computed(() => {
  const t = result.value?.total ?? 0
  return t >= 85 ? '#67c23a' : t >= 60 ? '#e6a23c' : '#f56c6c'
})

// 把后端维度字段名映射为中文展示名，未知字段原样返回
function dimName(k) { return { correctness: '正确性', style: '规范性', efficiency: '效率' }[k] || k }

// 复制文本到剪贴板（审计#14：AI 结果要能带走，不再靠手工划选）
async function copyText(text) {
  await navigator.clipboard.writeText(text || '')
  ElMessage.success('已复制')
}

// 复制完整批改结果（总分/维度/问题/建议/参考代码拼成文本）
function copyResult() {
  const r = result.value
  if (!r) return
  const dims = Object.entries(r.dimensions || {}).map(([k, v]) => `${dimName(k)} ${v}`).join('、')
  copyText([`批改总分：${r.total}（${r.source}）`, `维度：${dims}`, `评语：${r.comment}`,
    '问题：', ...(r.issues || []).map((i) => `- ${i}`),
    '建议：', ...(r.suggestions || []).map((s) => `- ${s}`),
    '参考优化代码：', r.optimized_code || ''].join('\n'))
}

// 选择本地 .py/.txt 文件后用 FileReader 读取文本填入代码框，并记录文件名
function onFile(file) {
  const raw = file.raw
  if (!raw) return
  const reader = new FileReader()
  reader.onload = () => { form.code = String(reader.result || ''); fileName.value = raw.name }
  reader.readAsText(raw)
}

// 提交批改：校验题目与代码非空后请求批改接口，并用结果更新来源标记；批改已落库，提交后刷新历史
async function submit() {
  if (!form.problem.trim()) { ElMessage.warning('请填写题目描述'); return }
  if (!form.code.trim()) { ElMessage.warning('请粘贴代码或上传文件'); return }
  loading.value = true
  try {
    result.value = await aiApi.grade({ ...form })
    source.value = result.value.source
    await loadHistory()
    if (auth.canManage) await loadRecords()
  } finally { loading.value = false }
}

// 加载我的批改历史
async function loadHistory() { history.value = await aiApi.gradeHistory() }
// 加载教学侧批改记录（教师限本人名下课程，后端已做数据范围过滤）
async function loadRecords() { records.value = await aiApi.gradeRecords() }

// 点击一条历史/记录：把当时保存的完整结果回填到右侧结果区回看
function viewHistory(h) {
  if (!h.result) return ElMessage.info('该记录无结果详情')
  result.value = h.result
  source.value = h.result.source || h.source
}

// 页面挂载时加载课程选项、我的批改历史；教师/管理员再加载学生批改记录
onMounted(async () => {
  fetchAiMode().then((m) => { if (m) source.value = m })
  if (!auth.canManage) {
    aiApi.snippets().then((list) => { snippets.value = list }).catch(() => {})
  }
  const res = await courseApi.list({ size: 100 })
  courses.value = res.items
  await loadHistory()
  if (auth.canManage) await loadRecords()
})
</script>

<style scoped>
.code-input :deep(textarea) { font-family: Consolas, Menlo, monospace; font-size: 13px; }
.score-row { display: flex; gap: 18px; flex-wrap: wrap; }
.dims { flex: 1; min-width: 220px; display: flex; flex-direction: column; gap: 10px; justify-content: center; }
.dim-row { display: flex; align-items: center; gap: 8px; }
.dim-name { width: 52px; font-size: 13px; }
.list { margin: 4px 0 10px; padding-left: 20px; line-height: 1.8; font-size: 14px; }
.code-block { background: #282c34; color: #abb2bf; padding: 12px; border-radius: 6px; overflow-x: auto; font-size: 13px; line-height: 1.6; }
.meta { color: #909399; font-size: 13px; }
.run-box { margin-top: 4px; border: 1px solid #e5e7eb; border-radius: 10px; padding: 12px 14px; background: #fbfcfe; }
.run-head { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; margin-bottom: 8px; }
.run-issues { margin: 0 0 8px; padding-left: 18px; color: #dc2626; line-height: 1.8; font-size: 13.5px; }
.run-out, .run-err { margin: 0 0 8px; background: #0f172a; padding: 10px 12px; border-radius: 8px; overflow: auto; max-height: 260px; font-family: Consolas, Menlo, monospace; font-size: 13px; white-space: pre-wrap; word-break: break-all; }
.run-out { color: #d1fae5; }
.run-err { color: #fca5a5; }
.hist-item { display: flex; align-items: center; gap: 10px; padding: 8px 4px; border-top: 1px solid #ebeef5; cursor: pointer; flex-wrap: wrap; }
.hist-item:first-of-type { border-top: none; }
.hist-item:hover { background: #f5f7fa; }
.hist-problem { flex: 1; min-width: 180px; font-size: 14px; }
</style>
