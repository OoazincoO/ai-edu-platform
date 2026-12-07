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
                <el-button :loading="running" style="margin-left:8px" @click="runCode">运行代码</el-button>
              </span>
            </div>
          </template>
          <div class="snippet-bar">
            <el-button type="primary" plain :loading="saving" @click="saveCode">保存代码</el-button>
            <el-select v-model="pickedId" clearable placeholder="我的代码片段" style="width:240px" @change="onPickSnippet">
              <el-option v-for="s in snippets" :key="s.id" :label="`${s.title}（${s.language}）`" :value="s.id" />
            </el-select>
            <el-button v-if="pickedId" type="danger" plain @click="deletePicked">删除片段</el-button>
            <span v-if="currentTitle" class="meta">当前片段：{{ currentTitle }}</span>
          </div>
          <CodeEditor v-model="code" :language="language" />
          <div v-if="runResult" class="run-box">
            <div class="run-head">
              <el-tag :type="runResult.status === 'ok' ? 'success' : runResult.status === 'blocked' ? 'danger' : 'warning'">{{ runStatusText }}</el-tag>
              <span class="meta" style="margin-left:8px">耗时 {{ runResult.duration_ms }} ms</span>
              <span class="meta" style="margin-left:8px">代码先过安全检查，通过后在沙箱中编译运行（AI 改过的代码同样要过这一关）</span>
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
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { aiApi } from '../api'
import { fetchAiMode } from '../utils/aiMode'
import CodeEditor from '../components/CodeEditor.vue'

// 各语言的起始示例（与运行环境的约定一致：Java 入口类名为 Main）
const SAMPLES = {
  Python: 'def two_sum(nums, target):\n    seen = {}\n    for i, n in enumerate(nums):\n        if target - n in seen:\n            return [seen[target - n], i]\n        seen[n] = i\n    return []\n\nprint(two_sum([2, 7, 11, 15], 9))\n',
  Java: 'public class Main {\n    public static void main(String[] args) {\n        int[] nums = {2, 7, 11, 15};\n        int target = 9;\n        for (int i = 0; i < nums.length; i++) {\n            for (int j = i + 1; j < nums.length; j++) {\n                if (nums[i] + nums[j] == target) {\n                    System.out.println(i + ", " + j);\n                }\n            }\n        }\n    }\n}\n',
  C: '#include <stdio.h>\n\nint main() {\n    int nums[] = {2, 7, 11, 15};\n    int target = 9;\n    for (int i = 0; i < 4; i++) {\n        for (int j = i + 1; j < 4; j++) {\n            if (nums[i] + nums[j] == target) {\n                printf("%d, %d\\n", i, j);\n            }\n        }\n    }\n    return 0;\n}\n',
  'C++': '#include <iostream>\n#include <vector>\nusing namespace std;\n\nint main() {\n    vector<int> nums = {2, 7, 11, 15};\n    int target = 9;\n    for (int i = 0; i < (int)nums.size(); i++) {\n        for (int j = i + 1; j < (int)nums.size(); j++) {\n            if (nums[i] + nums[j] == target) {\n                cout << i << ", " << j << endl;\n            }\n        }\n    }\n    return 0;\n}\n',
  JavaScript: 'function twoSum(nums, target) {\n  const seen = new Map();\n  for (let i = 0; i < nums.length; i++) {\n    if (seen.has(target - nums[i])) {\n      return [seen.get(target - nums[i]), i];\n    }\n    seen.set(nums[i], i);\n  }\n  return [];\n}\n\nconsole.log(twoSum([2, 7, 11, 15], 9));\n'
}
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
const code = ref(SAMPLES.Python)
const instruction = ref('')
const editing = ref(false)
const proposal = ref(null)
const running = ref(false)
const runResult = ref(null)
// 代码保存：片段列表、当前载入的片段、下拉里选中的片段
const snippets = ref([])
const currentId = ref(null)
const currentTitle = ref('')
const pickedId = ref(null)
const saving = ref(false)
let loadingSnippet = false

const runStatusText = computed(() => ({
  blocked: '安全检查未通过，未执行',
  ok: '运行成功',
  error: '运行出错',
  timeout: '运行超时（已强制停止）',
  compile_error: '编译失败',
  unavailable: '该语言环境未在服务器安装'
}[runResult.value?.status] || ''))

// 切换语言时载入该语言示例；从片段载入触发的语言切换不走这里（会把片段冲掉）
function loadSample() {
  if (loadingSnippet) return
  code.value = SAMPLES[language.value]
  runResult.value = null
  proposal.value = null
  currentId.value = null
  currentTitle.value = ''
  pickedId.value = null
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
  runResult.value = null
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
  runResult.value = null
  ElMessage.success('已应用到编辑器，可以点「运行代码」验证')
}

// 运行当前编辑器代码：走现成的安全检查 + 沙箱接口
async function runCode() {
  if (!code.value.trim()) { ElMessage.warning('先写点代码再运行'); return }
  running.value = true
  runResult.value = null
  try {
    runResult.value = await aiApi.runCode(code.value, language.value)
  } catch {
    ElMessage.error('运行请求失败')
  } finally {
    running.value = false
  }
}

onMounted(() => {
  fetchAiMode().then((m) => { if (m) source.value = m })
  loadSnippets()
})
</script>

<style scoped>
.card-head { display: flex; align-items: center; justify-content: space-between; }
.snippet-bar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
.chips { margin: 8px 0 10px; display: flex; flex-wrap: wrap; gap: 6px; }
.chip { cursor: pointer; }
.proposal { margin-top: 14px; border-top: 1px dashed #e5e7eb; padding-top: 12px; }
.explain { margin: 4px 0 10px; line-height: 1.7; color: #374151; font-size: 14px; }
.meta { color: #909399; font-size: 13px; }
.run-box { margin-top: 12px; border: 1px solid #e5e7eb; border-radius: 10px; padding: 12px 14px; background: #fbfcfe; }
.run-head { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; margin-bottom: 8px; }
.run-issues { margin: 0 0 8px; padding-left: 18px; color: #dc2626; line-height: 1.8; font-size: 13.5px; }
.run-out, .run-err { margin: 0 0 8px; background: #0f172a; padding: 10px 12px; border-radius: 8px; overflow: auto; max-height: 260px; font-family: Consolas, Menlo, monospace; font-size: 13px; white-space: pre-wrap; word-break: break-all; }
.run-out { color: #d1fae5; }
.run-err { color: #fca5a5; }
</style>
