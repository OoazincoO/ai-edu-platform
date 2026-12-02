<!-- 页面用途：AI 作业自动批改，粘贴或上传代码后展示总分、各维度评分、问题列表、修改建议与参考优化代码 -->
<template>
  <div class="page">
    <el-alert :type="source === 'llm' ? 'success' : 'warning'" :closable="false" show-icon style="margin-bottom:12px"
      :title="source === 'llm' ? '当前模式：真实大模型（llm）' : '当前模式：规则模拟（rule-mock）— 用语法编译检查 + AST 结构分析 + 规范规则打分，配置 LLM_API_KEY 后可切换真实大模型批改'" />
    <el-row :gutter="12">
      <el-col :xs="24" :sm="13">
        <el-card>
          <template #header>提交作业</template>
          <el-form label-width="80px">
            <el-form-item label="题目描述">
              <el-input v-model="form.problem" type="textarea" :rows="3" placeholder="粘贴编程题目要求" />
            </el-form-item>
            <el-form-item label="语言">
              <el-select v-model="form.language" style="width:140px">
                <el-option label="Python" value="Python" />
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
              <el-button type="primary" :loading="loading" style="margin-left:12px" @click="submit">开始批改</el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-col>
      <el-col :xs="24" :sm="11">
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
          <h4>参考优化代码</h4>
          <pre class="code-block">{{ result.optimized_code }}</pre>
        </el-card>
        <el-card v-else><el-empty description="提交代码后这里显示评分与建议" /></el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { aiApi } from '../api'

// 批改提交表单：题目描述（默认预填两数之和示例题）、待批改代码与语言
const form = reactive({
  problem: '两数之和：给定整数数组 nums 和目标值 target，返回和为 target 的两个元素的下标。',
  code: '',
  language: 'Python'
})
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

// 选择本地 .py/.txt 文件后用 FileReader 读取文本填入代码框，并记录文件名
function onFile(file) {
  const raw = file.raw
  if (!raw) return
  const reader = new FileReader()
  reader.onload = () => { form.code = String(reader.result || ''); fileName.value = raw.name }
  reader.readAsText(raw)
}

// 提交批改：校验题目与代码非空后请求批改接口，并用结果更新来源标记
async function submit() {
  if (!form.problem.trim()) { ElMessage.warning('请填写题目描述'); return }
  if (!form.code.trim()) { ElMessage.warning('请粘贴代码或上传文件'); return }
  loading.value = true
  try {
    result.value = await aiApi.grade({ ...form })
    source.value = result.value.source
  } finally { loading.value = false }
}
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
</style>
