<!-- 页面用途：AI 学习路径推荐，按学习目标、当前水平与规划周期生成分阶段课程路径，可收藏或直接开始学习推荐课程 -->
<template>
  <div class="page">
    <el-alert :type="source === 'llm' ? 'success' : 'warning'" :closable="false" show-icon style="margin-bottom:12px"
      :title="source === 'llm' ? '当前模式：真实大模型（llm）— 本路径由大模型在课程库候选内编排生成' : '当前模式：规则编排（rule-mock）— 按目标关键词匹配课程库并结合你的学习记录分阶段编排；配置 LLM_API_KEY 后将由大模型编排'" />
    <el-card>
      <el-form :inline="true" @submit.prevent="generate">
        <el-form-item label="学习目标">
          <el-input v-model="form.goal" placeholder="如：AI 工程师 / 机器学习 / 后端开发" style="width:260px" />
        </el-form-item>
        <el-form-item label="当前水平">
          <el-select v-model="form.level" style="width:120px">
            <el-option label="入门" value="入门" /><el-option label="进阶" value="进阶" /><el-option label="高级" value="高级" />
          </el-select>
        </el-form-item>
        <el-form-item label="规划周期(周)">
          <el-input-number v-model="form.weeks" :min="1" :max="52" />
        </el-form-item>
        <el-form-item><el-button type="primary" :loading="loading" @click="generate">生成学习路径</el-button></el-form-item>
      </el-form>
    </el-card>

    <template v-if="result">
      <el-alert type="info" :closable="false" style="margin-top:12px"
        :title="`总预计时长约 ${result.total_estimated_hours} 小时 · ${result.tips}`" />
      <div style="margin-top:8px"><el-button size="small" @click="copyPath">复制学习路径</el-button></div>
      <el-alert v-if="result.already_completed?.length" type="success" :closable="false" style="margin-top:8px"
        :title="`已学完（已从路径中剔除）：${result.already_completed.join('、')}`" />
      <div v-for="stage in result.stages" :key="stage.name" style="margin-top:14px">
        <h3 style="margin:6px 0">{{ stage.name }} <small class="dim">{{ stage.description }}</small></h3>
        <el-row :gutter="12">
          <el-col v-for="c in stage.courses" :key="c.course_id" :xs="24" :sm="12">
            <el-card shadow="hover">
              <h4 class="m0 clickable" @click="router.push(`/courses/${c.course_id}`)">{{ c.title }}</h4>
              <p class="meta">{{ c.category }} · {{ c.level }} · 预计 {{ c.estimated_hours }} 小时</p>
              <el-progress v-if="c.progress > 0" :percentage="Math.round(c.progress)" style="margin:6px 0" />
              <p class="reason">{{ c.reason }}</p>
              <el-button size="small" @click="fav(c)">收藏</el-button>
              <el-button size="small" type="primary" @click="start(c)">开始学习</el-button>
            </el-card>
          </el-col>
        </el-row>
      </div>
      <el-empty v-if="result.stages.length === 0" description="暂无匹配课程，换个目标试试" />
    </template>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { aiApi, courseApi } from '../api'
import { fetchAiMode } from '../utils/aiMode'

// 路由跳转对象，用于进入课程详情与我的学习
const router = useRouter()
// 路径生成表单：学习目标、当前水平与规划周期（周）
const form = reactive({ goal: 'AI 工程师 / 机器学习', level: '入门', weeks: 8 })
// 生成的学习路径结果（含阶段、推荐课程与预计时长）
const result = ref(null)
// 生成请求进行中状态
const loading = ref(false)
// 后端回答来源标记：llm 真实大模型 / rule-mock 规则模拟，用于顶部模式提示
const source = ref('rule-mock')

// 进页面先向后端确认真实 AI 模式，避免横幅默认停在 rule-mock 与实际不符
onMounted(() => { fetchAiMode().then((m) => { if (m) source.value = m }) })

// 生成学习路径：校验目标非空后提交表单，并用返回结果更新来源标记
async function generate() {
  if (!form.goal.trim()) { ElMessage.warning('请先填写学习目标'); return }
  loading.value = true
  try {
    result.value = await aiApi.learningPath({ ...form })
    source.value = result.value.source
  } finally { loading.value = false }
}

// 复制整条学习路径为文本（审计#14：AI 结果要能带走）
async function copyPath() {
  const r = result.value
  if (!r) return
  const lines = [`学习路径：${r.goal}（${r.level}，${r.weeks_hint} 周，来源 ${r.source}）`, r.tips]
  for (const s of r.stages) {
    lines.push('', `【${s.name}】${s.description}`)
    for (const c of s.courses) lines.push(`- 《${c.title}》（${c.level}，约 ${c.estimated_hours} 小时）：${c.reason}`)
  }
  await navigator.clipboard.writeText(lines.join('\n'))
  ElMessage.success('学习路径已复制')
}

// 收藏推荐课程，并提示后端返回的收藏结果文案
async function fav(c) {
  const res = await courseApi.toggleFavorite(c.course_id)
  ElMessage.success(res.msg)
}

// 开始学习推荐课程：直接生成学习记录时跳我的学习；付费课程则提示先完成支付
async function start(c) {
  const res = await courseApi.start(c.course_id)
  if (res.type === 'learning') { ElMessage.success('已开始学习'); router.push('/my/learning') }
  else ElMessage.warning(res.msg || '付费课程请先完成支付')
}
</script>

<style scoped>
.m0 { margin: 0 0 6px; }
.meta { color: #909399; font-size: 13px; margin: 0; }
.reason { font-size: 13px; color: #606266; line-height: 1.6; }
.dim { color: #909399; font-weight: normal; font-size: 13px; }
.clickable { cursor: pointer; color: #409eff; }
</style>
