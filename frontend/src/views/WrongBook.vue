<!-- 页面用途：学生错题本：汇总本人全部考试作答中答错的题目，按课程分组，
     展开可见选项对错标注与我的答案/正确答案对照；题目无解析字段时不展示解析区 -->
<template>
  <div class="page wrong-book">
    <div class="wb-head">
      <h1 class="wb-title">错题本</h1>
      <p class="wb-sub">共 {{ total }} 道错题，来自你参加过的考试。展开题目可查看答案对照，针对性复盘。</p>
    </div>

    <div v-loading="loading">
      <el-empty v-if="!loading && groups.length === 0" description="暂无错题，做过的考试都答对了，继续保持" />

      <el-card v-for="g in groups" :key="g.course_id" class="group-card" shadow="never">
        <template #header>
          <span class="group-name">{{ g.course_title || '课程' }}</span>
          <el-tag size="small" type="danger" class="group-tag">{{ g.items.length }} 道错题</el-tag>
        </template>
        <el-collapse>
          <el-collapse-item v-for="it in g.items" :key="it.exam_id + '-' + it.question_id">
            <template #title>
              <span class="q-head">
                <el-tag size="small" type="info">{{ typeName(it.qtype) }}</el-tag>
                <span class="q-exam">{{ it.exam_title }}</span>
                <span class="q-content">{{ it.content }}</span>
              </span>
            </template>
            <div class="q-body">
              <p class="q-content-full">{{ it.content }}</p>
              <div class="q-options">
                <div v-for="(op, oi) in it.options" :key="oi"
                  :class="['q-option', { correct: it.correct_answer.includes(oi), mine: it.my_answer.includes(oi) && !it.correct_answer.includes(oi) }]">
                  <span class="op-letter">{{ letter(oi) }}</span>
                  <span class="op-text">{{ op }}</span>
                  <el-tag v-if="it.correct_answer.includes(oi)" size="small" type="success">正确答案</el-tag>
                  <el-tag v-if="it.my_answer.includes(oi) && !it.correct_answer.includes(oi)" size="small" type="danger">我的答案</el-tag>
                </div>
              </div>
              <p class="q-compare">
                我的答案：<b class="bad">{{ answerText(it.my_answer) }}</b>
                · 正确答案：<b class="good">{{ answerText(it.correct_answer) }}</b>
                · 本题 {{ it.score }} 分
                · 作答于 {{ fmtTime(it.submitted_at) }}
              </p>
              <p v-if="it.explanation" class="q-exp">解析：{{ it.explanation }}</p>
            </div>
          </el-collapse-item>
        </el-collapse>
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { teachingApi } from '../api'

// 错题原始列表与总数：接口按作答时间倒序返回，分组在前端完成
const loading = ref(true)
const items = ref([])
const total = ref(0)

const QTYPE_NAMES = { single: '单选', multiple: '多选', judge: '判断' }
function typeName(t) { return QTYPE_NAMES[t] || t }
function letter(i) { return String.fromCharCode(65 + i) }
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }
// 下标数组转字母串；未作答时显示「未作答」
function answerText(arr) {
  if (!arr || arr.length === 0) return '未作答'
  return arr.map(letter).join('、')
}

// 按课程分组（保持接口的最近作答优先顺序）
const groups = computed(() => {
  const map = new Map()
  for (const it of items.value) {
    const key = it.course_id
    if (!map.has(key)) map.set(key, { course_id: key, course_title: it.course_title, items: [] })
    map.get(key).items.push(it)
  }
  return [...map.values()]
})

async function load() {
  loading.value = true
  try {
    const res = await teachingApi.myWrongQuestions()
    items.value = res.items || []
    total.value = res.total || 0
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '错题本加载失败，请稍后重试')
  } finally { loading.value = false }
}

onMounted(load)
</script>

<style scoped>
.wb-head { margin-bottom: 18px; }
.wb-title { margin: 0 0 6px; font-size: 30px; font-weight: 700; color: #1d1d1f; }
.wb-sub { margin: 0; color: #6e6e73; font-size: 14px; }
.group-card { margin-bottom: 16px; }
.group-name { font-weight: 700; font-size: 15px; color: #1d1d1f; }
.group-tag { margin-left: 10px; }
.q-head { display: inline-flex; align-items: center; gap: 8px; min-width: 0; }
.q-exam { color: #86868b; font-size: 13px; flex: none; }
.q-content { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 520px; }
.q-body { padding: 4px 2px 8px; }
.q-content-full { margin: 0 0 10px; font-weight: 600; color: #1d1d1f; }
.q-options { display: flex; flex-direction: column; gap: 6px; margin-bottom: 10px; }
.q-option {
  display: flex; align-items: center; gap: 8px; padding: 8px 12px;
  border: 1px solid #e3e3e6; border-radius: 10px; background: #fff;
}
.q-option.correct { border-color: #95d475; background: #f0f9eb; }
.q-option.mine { border-color: #fab6b6; background: #fef0f0; }
.op-letter { font-weight: 700; color: #6e6e73; }
.op-text { flex: 1; }
.q-compare { margin: 0; font-size: 13px; color: #6e6e73; }
.q-compare .bad { color: #f56c6c; }
.q-compare .good { color: #67c23a; }
.q-exp { margin: 8px 0 0; font-size: 13px; color: #6e6e73; background: #f5f5f7; border-radius: 10px; padding: 8px 12px; }
</style>
