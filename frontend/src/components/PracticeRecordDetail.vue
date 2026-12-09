<!-- 组件用途：实训记录「提交详情」共用展示——方案/电路与程序（含 C 代码）/作品/教师评分/全程留痕，
     实训页老师详情弹窗与后台学员名单的「提交情况」弹窗共用同一份实现，避免两处漂移。
     数据来自后端 record_out：全部字段已下发，本组件纯展示、不发请求。 -->
<template>
  <div class="record-detail">
    <p class="head-line"><b>{{ record.student_name }}</b> · {{ record.project_title }} · 阶段：{{ stageLabel(record.stage) }}</p>

    <h4>设计方案
      <el-tag v-if="record.design_confirmed_at" size="small" type="success">已确认 · {{ fmtTime(record.design_confirmed_at) }}</el-tag>
      <el-tag v-else size="small" type="info">未确认</el-tag>
    </h4>
    <p class="readonly-text">{{ record.design_text || '（未提交）' }}</p>
    <p v-if="record.design_file_url" class="meta">方案文件：<a :href="record.design_file_url" target="_blank">{{ fileName(record.design_file_url) }}</a></p>
    <FeedbackView v-if="record.design_feedback" :feedback="record.design_feedback" :source="record.design_source" kind="design" />

    <h4>电路与程序
      <el-tag v-if="record.impl_confirmed_at" size="small" type="success">已确认 · {{ fmtTime(record.impl_confirmed_at) }}</el-tag>
      <el-tag v-else size="small" type="info">未确认</el-tag>
    </h4>
    <p class="meta" v-if="record.circuit_netlist_url">
      预览图：<a :href="record.circuit_preview_url" target="_blank">打开</a> ·
      源文件：<a :href="record.circuit_source_url" target="_blank">下载</a> ·
      网表：<a :href="record.circuit_netlist_url" target="_blank">下载</a>
    </p>
    <p class="readonly-text">{{ record.circuit_desc || '（未提交）' }}</p>
    <p class="sub-title">软件程序</p>
    <p v-if="record.code_archive_url" class="meta">程序压缩包：<a :href="record.code_archive_url" target="_blank">{{ fileName(record.code_archive_url) }}</a>（源码工程打包提交）</p>
    <pre v-if="record.code_text" class="code-view">{{ record.code_text }}</pre>
    <p v-if="!record.code_archive_url && !record.code_text" class="meta">（未提交）</p>
    <FeedbackView v-if="record.impl_feedback" :feedback="record.impl_feedback" :source="record.impl_source" kind="impl" />

    <h4>作品</h4>
    <ul class="file-list"><li v-for="(f, i) in record.final_files || []" :key="i"><a :href="f" target="_blank">{{ fileName(f) }}</a></li></ul>
    <p class="readonly-text">{{ record.final_note || '' }}</p>
    <el-alert v-if="record.teacher_score !== null && record.teacher_score !== undefined" type="success" :closable="false"
      :title="`教师评分：${record.teacher_score} 分`" :description="record.teacher_comment || ''" />

    <h4>全程留痕</h4>
    <ul v-if="historyItems.length" class="history-list">
      <li v-for="(item, i) in historyItems" :key="i">
        <span class="h-time">{{ item.time }}</span>
        <span class="h-text">{{ item.text }}</span>
      </li>
    </ul>
    <p v-else class="meta">（暂无留痕）</p>
  </div>
</template>

<script setup>
// 留痕条目结构（后端 _history 写入）：{"at": ISO 时间, "action": 动作代码, "detail": 详情或 null}；
// 渲染时把 action 映射成中文文案并拼上 detail，未知 action / 异常结构做容错原样展示
import { computed } from 'vue'
import { FeedbackView } from './PracticeWidgets'

const props = defineProps({ record: { type: Object, required: true } })

function stageLabel(s) {
  return { design: '设计方案', implement: '电路与程序', final: '待提交作品', done: '已完成' }[s] || s
}
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }
function fileName(u) { return (u || '').split('/').pop() }

const SOURCE_LABEL = { llm: '真实大模型', 'rule-mock': '规则模式' }
function actionText(item) {
  const a = item.action
  const d = item.detail
  switch (a) {
    case 'select_project': return `选定项目${d ? '：' + d : ''}`
    case 'submit_design': return '提交设计方案'
    case 'design_review': return `AI 检测设计方案${d ? '（' + (SOURCE_LABEL[d] || d) + '）' : ''}`
    case 'design_confirm': return '学生确认设计方案无误，进入下一阶段'
    case 'submit_implement': return '提交电路与程序'
    case 'implement_review': return `AI 检测电路与程序${d ? '（' + (SOURCE_LABEL[d] || d) + '）' : ''}`
    case 'implement_confirm': return '学生确认电路与程序无误，进入下一阶段'
    case 'rollback_stage': return `学生回退到${d || '上一'}阶段修改`
    case 'submit_final': return '提交作品'
    case 'teacher_score': return `教师评分${d ? '：' + d + ' 分' : ''}`
    case 'change_project_request': return `提交更换项目申请${d ? '（' + d + '）' : ''}`
    case 'change_project_approved': return `更换项目申请获批${d ? '：' + d : ''}`
    case 'change_project_rejected': return `更换项目申请被驳回${d ? '：' + d : ''}`
    default: return d ? `${a}：${d}` : String(a || '（未知事件）')
  }
}

const historyItems = computed(() => {
  const raw = Array.isArray(props.record.history) ? props.record.history : []
  return raw.map((item) => {
    if (typeof item === 'string') return { time: '', text: item }
    if (item && typeof item === 'object') return { time: fmtTime(item.at), text: actionText(item) }
    return { time: '', text: String(item) }
  })
})
</script>

<style scoped>
.record-detail h4 { margin: 18px 0 8px; display: flex; align-items: center; gap: 8px; }
.record-detail h4:first-of-type { margin-top: 14px; }
.head-line { margin: 0; }
.sub-title { margin: 10px 0 6px; font-weight: 600; font-size: 13px; }
.readonly-text { white-space: pre-wrap; line-height: 1.8; margin: 0; }
.meta { color: var(--el-text-color-secondary); font-size: 13px; }
.code-view {
  font-family: Consolas, Menlo, monospace; font-size: 13px; line-height: 1.6;
  white-space: pre; overflow: auto; max-height: 320px;
  background: var(--el-fill-color-light); border: 1px solid var(--el-border-color-lighter);
  border-radius: 6px; padding: 12px; margin: 0;
}
.file-list { list-style: none; padding: 0; margin: 6px 0; }
.file-list li { line-height: 2; }
.history-list { list-style: none; padding: 0; margin: 0; }
.history-list li {
  display: flex; gap: 12px; padding: 7px 0;
  border-bottom: 1px dashed var(--el-border-color-lighter); line-height: 1.6;
}
.history-list li:last-child { border-bottom: none; }
.h-time { color: var(--el-text-color-secondary); font-size: 13px; min-width: 118px; flex-shrink: 0; }
.h-text { font-size: 14px; }
</style>
