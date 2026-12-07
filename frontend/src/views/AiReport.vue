<!-- 页面用途：AI 学习报告，按周/月汇总学习时长与进度，用图表展示类别分布与各课进度，并给出薄弱点和下阶段建议 -->
<template>
  <div class="page">
    <el-alert :type="source === 'llm' ? 'success' : 'warning'" :closable="false" show-icon style="margin-bottom:12px"
      :title="source === 'llm' ? '当前模式：真实大模型（llm）' : '当前模式：规则模拟（rule-mock）— 按学习记录统计汇总并按规则识别薄弱点，配置 LLM_API_KEY 后摘要可切换真实大模型'" />
    <el-card>
      <el-radio-group v-model="period" @change="load">
        <el-radio-button value="week">本周报告</el-radio-button>
        <el-radio-button value="month">本月报告</el-radio-button>
      </el-radio-group>
      <el-button style="margin-left:10px" :loading="loading" @click="load">刷新报告</el-button>
      <el-button v-if="report" style="margin-left:10px" @click="exportMarkdown">导出 Markdown</el-button>
      <el-button v-if="report" @click="copySummary">复制摘要</el-button>
      <span v-if="report" class="meta" style="margin-left:10px">生成时间：{{ fmtTime(report.generated_at) }}</span>
    </el-card>

    <template v-if="report">
      <el-row :gutter="12" style="margin-top:12px">
        <el-col :xs="12" :sm="6"><el-card><el-statistic title="学习时长(分钟)" :value="report.total_study_minutes" /></el-card></el-col>
        <el-col :xs="12" :sm="6"><el-card><el-statistic title="学习课程数" :value="report.course_count" /></el-card></el-col>
        <el-col :xs="12" :sm="6"><el-card><el-statistic title="平均进度(%)" :value="report.avg_progress" /></el-card></el-col>
        <el-col :xs="12" :sm="6"><el-card><el-statistic title="已完成课程" :value="report.completed_count" /></el-card></el-col>
      </el-row>

      <el-card style="margin-top:12px"><p style="margin:0;line-height:1.8">{{ report.summary }}</p></el-card>

      <el-row :gutter="12" style="margin-top:12px">
        <el-col :xs="24" :sm="12"><el-card><template #header>课程类别时长分布</template><div ref="pieEl" class="chart"></div></el-card></el-col>
        <el-col :xs="24" :sm="12"><el-card><template #header>各课程进度</template><div ref="barEl" class="chart"></div></el-card></el-col>
      </el-row>

      <el-row :gutter="12" style="margin-top:12px">
        <el-col :xs="24" :sm="12">
          <el-card>
            <template #header>薄弱点</template>
            <el-empty v-if="report.weak_points.length === 0" description="暂无薄弱点，保持节奏" :image-size="60" />
            <el-table v-else :data="report.weak_points" stripe>
              <el-table-column prop="course_title" label="课程" min-width="140" />
              <el-table-column label="进度" width="90"><template #default="{ row }">{{ Math.round(row.progress) }}%</template></el-table-column>
              <el-table-column prop="reason" label="原因" min-width="160" />
            </el-table>
          </el-card>
        </el-col>
        <el-col :xs="24" :sm="12">
          <el-card>
            <template #header>下阶段建议</template>
            <ul class="list"><li v-for="(s, i) in report.suggestions" :key="i">{{ s }}</li></ul>
            <el-divider />
            <p class="meta">{{ report.note }}</p>
          </el-card>
        </el-col>
      </el-row>
    </template>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { aiApi } from '../api'
import { fetchAiMode } from '../utils/aiMode'

// 报告周期：week 本周 / month 本月
const period = ref('week')
// 报告数据：统计指标、摘要、类别分布、各课进度、薄弱点与建议，未加载时为空
const report = ref(null)
// 报告加载进行中状态
const loading = ref(false)
// 后端报告来源标记：llm 真实大模型 / rule-mock 规则模拟，用于顶部模式提示
const source = ref('rule-mock')
// 饼图与条形图的 DOM 容器引用，供 ECharts 初始化
const pieEl = ref(null)
const barEl = ref(null)

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// ECharts 图表实例（饼图、条形图），非响应式保存以便手动销毁与重绘
let pieChart = null
let barChart = null

// 图表宽度自适应：窗口（含移动端旋转/缩放）尺寸变化时 resize，避免 375px 下溢出
function onResize() {
  pieChart?.resize()
  barChart?.resize()
}

// 渲染两张图表：先销毁旧实例再按最新报告数据绘制类别时长饼图与各课程进度条形图
function renderCharts() {
  if (!report.value) return
  if (pieEl.value) {
    pieChart?.dispose()
    const chart = echarts.init(pieEl.value)
    pieChart = chart
    chart.setOption({
      tooltip: { trigger: 'item' },
      series: [{
        type: 'pie', radius: ['40%', '70%'],
        data: report.value.category_distribution.map((d) => ({ name: d.name, value: d.minutes })),
        label: { formatter: '{b}: {c}分钟' }
      }]
    })
  }
  if (barEl.value) {
    barChart?.dispose()
    const chart = echarts.init(barEl.value)
    barChart = chart
    const list = report.value.progress_list
    chart.setOption({
      tooltip: {},
      xAxis: { type: 'value', max: 100 },
      yAxis: { type: 'category', data: list.map((d) => d.course_title).reverse(),
               axisLabel: { formatter: (v) => (v.length > 10 ? v.slice(0, 10) + '…' : v) } },
      series: [{ type: 'bar', data: list.map((d) => Math.round(d.progress)).reverse(),
                 itemStyle: { color: '#409eff' }, label: { show: true, formatter: '{c}%' } }]
    })
  }
}

// 把报告拼成 Markdown 文本（导出与复制共用，审计#14：AI 结果要能带走）
function reportMarkdown() {
  const r = report.value
  if (!r) return ''
  const lines = [
    `# 学习报告（${period.value === 'week' ? '本周' : '本月'}）`,
    '',
    r.summary,
    '',
    `- 学习时长：${r.total_study_minutes} 分钟`,
    `- 学习课程数：${r.course_count}（已完成 ${r.completed_count}）`,
    `- 平均进度：${r.avg_progress}%`,
    '',
    '## 各课程进度',
    ...r.progress_list.map((p) => `- 《${p.course_title}》：${Math.round(p.progress)}%（${p.study_minutes} 分钟）`),
    '',
    '## 薄弱点',
    ...(r.weak_points.length ? r.weak_points.map((w) => `- 《${w.course_title}》：${w.reason}`) : ['- 暂无']),
    '',
    '## 下阶段建议',
    ...r.suggestions.map((s) => `- ${s}`),
    '',
    `> 数据来源：${r.source} · 生成时间 ${fmtTime(r.generated_at)}`
  ]
  return lines.join('\n')
}

// 导出报告为 .md 文件下载
function exportMarkdown() {
  const blob = new Blob([reportMarkdown()], { type: 'text/markdown;charset=utf-8' })
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = `学习报告-${period.value === 'week' ? '本周' : '本月'}.md`
  a.click()
  URL.revokeObjectURL(a.href)
  ElMessage.success('报告已导出')
}

// 复制报告摘要到剪贴板
async function copySummary() {
  await navigator.clipboard.writeText(reportMarkdown())
  ElMessage.success('报告已复制')
}

// 按当前周期加载报告，更新来源标记后等 DOM 更新完成再渲染图表
async function load() {
  loading.value = true
  try {
    report.value = await aiApi.report(period.value)
    source.value = report.value.source
    await nextTick()
    renderCharts()
  } finally { loading.value = false }
}

// 页面挂载时注册窗口尺寸监听并加载报告
onMounted(() => {
  fetchAiMode().then((m) => { if (m) source.value = m })
  window.addEventListener('resize', onResize)
  load()
})
// 页面卸载前移除尺寸监听并销毁图表实例，释放资源
onBeforeUnmount(() => {
  window.removeEventListener('resize', onResize)
  pieChart?.dispose()
  barChart?.dispose()
})
</script>

<style scoped>
.chart { height: 280px; width: 100%; }
@media (max-width: 640px) {
  .chart { height: 220px; }
}
.list { margin: 0; padding-left: 20px; line-height: 1.9; font-size: 14px; }
.meta { color: #909399; font-size: 13px; line-height: 1.7; }
</style>
