<!-- 页面用途：参加考试——学生作答页（交卷自动判分）；已交卷时展示复盘（正确答案与得分） -->
<template>
  <div class="page" v-loading="loading">
    <el-button link :icon="ArrowLeft" @click="router.push('/teaching')">返回作业及考试</el-button>
    <el-alert v-if="loadError" type="error" :closable="false" class="load-error"
      :title="loadError" show-icon />
    <template v-if="exam">
      <el-card class="head">
        <h2>{{ exam.title }}</h2>
        <p class="meta">{{ exam.course_title }} · 共 {{ exam.question_count }} 题 · 总分 {{ exam.total_score }} 分
          <span v-if="exam.duration_minutes"> · 建议时长 {{ exam.duration_minutes }} 分钟</span>
          <span v-if="exam.deadline"> · 截止 {{ String(exam.deadline).replace('T', ' ').slice(0, 16) }}</span></p>
        <p v-if="exam.description" class="meta">{{ exam.description }}</p>
      </el-card>

      <!-- 复盘模式 -->
      <template v-if="result">
        <el-alert type="success" :closable="false" class="result-bar"
          :title="`你的成绩：${result.score} / ${result.total_score} 分`" />
        <el-card v-for="(d, i) in result.detail" :key="d.question_id" class="q-card">
          <p class="q-title">{{ i + 1 }}. {{ d.content }}
            <el-tag size="small" :type="d.score === d.full_score ? 'success' : 'danger'">{{ d.score }} / {{ d.full_score }} 分</el-tag></p>
          <p v-for="(opt, oi) in d.options" :key="oi" class="opt"
             :class="{ right: d.correct_answer.includes(oi), mine: d.given.includes(oi) && !d.correct_answer.includes(oi) }">
            {{ 'ABCD'[oi] }}. {{ opt }}
            <span v-if="d.correct_answer.includes(oi)">（正确答案）</span>
            <span v-if="d.given.includes(oi)">（你的选择）</span>
          </p>
        </el-card>
      </template>

      <!-- 作答模式 -->
      <template v-else>
        <el-card v-for="(q, i) in exam.questions" :key="q.id" class="q-card">
          <p class="q-title">{{ i + 1 }}. {{ q.content }}
            <el-tag size="small" type="info">{{ q.qtype === 'single' ? '单选' : q.qtype === 'multiple' ? '多选' : '判断' }} · {{ q.score }} 分</el-tag></p>
          <el-radio-group v-if="q.qtype !== 'multiple'" v-model="singleAnswers[q.id]" class="opts">
            <el-radio v-for="(opt, oi) in q.options" :key="oi" :value="oi">{{ 'ABCD'[oi] }}. {{ opt }}</el-radio>
          </el-radio-group>
          <el-checkbox-group v-else v-model="multiAnswers[q.id]" class="opts">
            <el-checkbox v-for="(opt, oi) in q.options" :key="oi" :value="oi">{{ 'ABCD'[oi] }}. {{ opt }}</el-checkbox>
          </el-checkbox-group>
        </el-card>
        <div class="submit-bar">
          <el-button type="primary" size="large" :loading="submitting" @click="submit">交卷（自动判分，交卷后不可修改）</el-button>
        </div>
      </template>
    </template>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowLeft } from '@element-plus/icons-vue'
import { teachingApi } from '../api'

const route = useRoute()
const router = useRouter()
const id = Number(route.params.id)
const loading = ref(false)
const submitting = ref(false)
const exam = ref(null)
const result = ref(null)
const loadError = ref('')
const singleAnswers = reactive({})
const multiAnswers = reactive({})

function errMsg(e) { return e?.response?.data?.detail || '操作失败，请稍后重试' }

async function load() {
  loading.value = true
  try {
    exam.value = await teachingApi.examDetail(id)
    if (exam.value.attempted) {
      result.value = await teachingApi.myResult(id)
    }
  } catch (e) { loadError.value = errMsg(e); ElMessage.error(loadError.value) } finally { loading.value = false }
}

async function submit() {
  await ElMessageBox.confirm('交卷后自动判分且不能修改，确认交卷？', '确认交卷', { type: 'warning' })
  const answers = {}
  for (const q of exam.value.questions) {
    answers[q.id] = q.qtype === 'multiple'
      ? (multiAnswers[q.id] || [])
      : (singleAnswers[q.id] === undefined ? [] : [singleAnswers[q.id]])
  }
  submitting.value = true
  try {
    const r = await teachingApi.submitExam(id, { answers })
    ElMessage.success(`交卷成功，得分 ${r.score} / ${r.total_score}`)
    result.value = await teachingApi.myResult(id)
  } catch (e) { ElMessage.error(errMsg(e)) } finally { submitting.value = false }
}

onMounted(load)
</script>

<style scoped>
.head { margin: 10px 0 14px; }
.load-error { margin: 12px 0; }
.meta { color: #909399; font-size: 13px; }
.q-card { margin-bottom: 12px; }
.q-title { font-weight: 600; margin: 0 0 10px; }
.opts { display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
.opt { margin: 4px 0; color: #606266; }
.opt.right { color: #67c23a; font-weight: 600; }
.opt.mine { color: #f56c6c; }
.result-bar { margin-bottom: 12px; }
.submit-bar { text-align: center; margin: 18px 0 8px; }
</style>
