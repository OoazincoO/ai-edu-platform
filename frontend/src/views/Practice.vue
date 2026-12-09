<!-- 页面用途：实训课四阶段流程页——学生选项目→设计方案→电路与程序→提交作品（AI 检测给意见、学生自己确认推进）；任课老师在此管理项目与查看学生进度、评分 -->
<template>
  <div class="practice-page">
    <el-page-header @back="router.back()">
      <template #content><span class="page-title">实训流程 · {{ course?.title || '加载中' }}</span></template>
    </el-page-header>

    <el-skeleton v-if="loading" :rows="6" animated class="block" />
    <el-result v-else-if="loadError" icon="warning" title="无法打开实训流程" :sub-title="loadError">
      <template #extra><el-button type="primary" @click="router.back()">返回</el-button></template>
    </el-result>

    <!-- ============ 老师视图 ============ -->
    <template v-else-if="isTeacher">
      <el-tabs v-model="teacherTab" class="block">
        <el-tab-pane label="项目管理" name="projects">
          <div class="row-head">
            <span class="meta">学生只能从下列项目中选一个，项目由老师维护。</span>
            <el-button type="primary" size="small" @click="openProject()">新增项目</el-button>
          </div>
          <el-table :data="projects" stripe style="width:100%">
            <el-table-column prop="sort" label="#" width="50" />
            <el-table-column prop="title" label="项目" min-width="200" />
            <el-table-column prop="level" label="等级" width="70" />
            <el-table-column prop="source_type" label="来源" width="130" />
            <el-table-column prop="year" label="年份" width="70" />
            <el-table-column prop="deliverables" label="产出形式" min-width="180" />
            <el-table-column label="操作" width="130">
              <template #default="{ row }">
                <el-button size="small" link type="primary" @click="openProject(row)">编辑</el-button>
                <el-button size="small" link type="danger" @click="removeProject(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="学生进度" name="students">
          <el-empty v-if="records.length === 0" description="暂无学生开始实训" :image-size="56" />
          <el-table v-else :data="records" stripe style="width:100%">
            <el-table-column prop="student_name" label="学生" min-width="110" />
            <el-table-column prop="project_title" label="项目" min-width="180" />
            <el-table-column label="当前阶段" width="110">
              <template #default="{ row }"><el-tag size="small">{{ stageLabel(row.stage) }}</el-tag></template>
            </el-table-column>
            <el-table-column label="更新时间" width="170">
              <template #default="{ row }">{{ fmtTime(row.updated_at) }}</template>
            </el-table-column>
            <el-table-column label="评分" width="90">
              <template #default="{ row }">{{ row.teacher_score ?? '—' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="150">
              <template #default="{ row }">
                <el-button size="small" link type="primary" @click="openRecordDetail(row)">详情</el-button>
                <el-button v-if="row.stage === 'done'" size="small" link type="success" @click="openScore(row)">评分</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </template>

    <!-- ============ 学生视图 ============ -->
    <template v-else>
      <el-steps :active="stepActive" finish-status="success" align-center class="block steps">
        <el-step title="选项目" />
        <el-step title="设计方案" />
        <el-step title="电路与程序" />
        <el-step title="提交作品" />
      </el-steps>

      <el-alert v-if="!record" type="info" :closable="false" class="block"
        title="先从下面选定一个实训项目，随后按四个阶段逐步推进；每阶段的 AI 检测只给增修意见，是否进入下一阶段由你自己确认。" />

      <!-- 阶段一前置：选项目 -->
      <el-card v-if="!record || record.stage === 'design'" class="block" shadow="never">
        <template #header><b>第一步 · 选择实训项目</b></template>
        <div class="project-grid">
          <el-card v-for="p in projects" :key="p.id" shadow="hover"
            :class="['project-card', record?.project_id === p.id ? 'selected' : '']">
            <div class="p-head">
              <b>{{ p.title }}</b>
              <el-tag size="small" :type="levelType(p.level)">{{ p.level || '—' }}</el-tag>
            </div>
            <p class="meta">{{ p.source_type || '' }} · {{ p.year || '' }} 年</p>
            <p class="p-desc">{{ p.description }}</p>
            <p class="meta">产出形式：{{ p.deliverables }}</p>
            <el-button :type="record?.project_id === p.id ? 'success' : 'primary'" size="small"
              :disabled="record?.project_id === p.id" @click="selectProject(p)">
              {{ record?.project_id === p.id ? '已选定' : '选定此项目' }}
            </el-button>
          </el-card>
        </div>
      </el-card>

      <!-- 阶段一：设计方案 -->
      <el-card v-if="record" class="block" shadow="never">
        <template #header>
          <b>第二步 · 项目系统设计方案</b>
          <el-tag v-if="record.stage !== 'design'" size="small" type="success" class="head-tag">已确认</el-tag>
        </template>
        <template v-if="record.stage === 'design'">
          <el-input v-model="designText" type="textarea" :rows="10"
            placeholder="写明主控选型、模块划分、接口与供电、预期指标……" />
          <div class="actions">
            <el-button type="primary" :loading="saving" @click="submitDesign">提交/更新方案</el-button>
            <el-button :loading="reviewing" @click="reviewDesign">AI 检测</el-button>
            <el-button type="success" :disabled="!record.design_text" @click="confirmDesign">确认无误，进入下一阶段</el-button>
          </div>
        </template>
        <template v-else>
          <p class="readonly-text">{{ record.design_text }}</p>
        </template>
        <FeedbackView v-if="record.design_feedback" :feedback="record.design_feedback" :source="record.design_source" kind="design" />
      </el-card>

      <!-- 阶段二：电路与程序 -->
      <el-card v-if="record && ['implement', 'final', 'done'].includes(record.stage)" class="block" shadow="never">
        <template #header>
          <b>第三步 · 硬件电路图与软件程序（C 语言）</b>
          <el-tag v-if="record.stage !== 'implement'" size="small" type="success" class="head-tag">已确认</el-tag>
        </template>
        <template v-if="record.stage === 'implement'">
          <el-form label-width="110px">
            <el-form-item label="电路预览图">
              <UploadField v-model="implForm.circuit_preview_url" accept=".png,.jpg,.jpeg,.pdf" tip="png / jpg / pdf，页面展示用" />
            </el-form-item>
            <el-form-item label="EDA 源文件">
              <UploadField v-model="implForm.circuit_source_url" accept=".zip,.json,.sch,.kicad_sch" tip="嘉立创EDA / KiCad / Altium 等工程文件（可打包 zip）" />
            </el-form-item>
            <el-form-item label="网表文件">
              <UploadField v-model="implForm.circuit_netlist_url" accept=".net,.txt" tip="AI 据此解析连接关系，请务必从 EDA 导出网表" />
            </el-form-item>
            <el-form-item label="电路说明">
              <el-input v-model="implForm.circuit_desc" type="textarea" :rows="3" placeholder="说明电路组成、关键器件与连接关系" />
            </el-form-item>
            <el-form-item label="C 语言程序">
              <el-input v-model="implForm.code_text" type="textarea" :rows="10" class="code-input" placeholder="粘贴完整的 C 语言源程序" />
            </el-form-item>
          </el-form>
          <div class="actions">
            <el-button type="primary" :loading="saving" @click="submitImplement">提交/更新</el-button>
            <el-button :loading="reviewing" @click="reviewImplement">AI 检测</el-button>
            <el-button type="success" :disabled="!record.circuit_netlist_url" @click="confirmImplement">确认无误，进入下一阶段</el-button>
          </div>
        </template>
        <template v-else>
          <p class="meta">
            预览图：<a :href="record.circuit_preview_url" target="_blank">打开</a> ·
            源文件：<a :href="record.circuit_source_url" target="_blank">下载</a> ·
            网表：<a :href="record.circuit_netlist_url" target="_blank">下载</a>
          </p>
          <p class="readonly-text">{{ record.circuit_desc }}</p>
          <el-collapse><el-collapse-item title="查看 C 代码"><pre class="code-view">{{ record.code_text }}</pre></el-collapse-item></el-collapse>
        </template>
        <FeedbackView v-if="record.impl_feedback" :feedback="record.impl_feedback" :source="record.impl_source" kind="impl" />
      </el-card>

      <!-- 阶段三：提交作品 -->
      <el-card v-if="record && ['final', 'done'].includes(record.stage)" class="block" shadow="never">
        <template #header><b>第四步 · 提交作品</b></template>
        <template v-if="record.stage === 'final'">
          <el-upload action="/api/uploads/practice" :headers="uploadHeaders" name="file" multiple
            :show-file-list="false" :on-success="onFinalFileSuccess" :on-error="onUploadError">
            <el-button type="primary" plain>上传作品/报告文件</el-button>
          </el-upload>
          <ul class="file-list">
            <li v-for="(f, i) in finalFiles" :key="i">
              <a :href="f" target="_blank">{{ fileName(f) }}</a>
              <el-button link type="danger" size="small" @click="finalFiles.splice(i, 1)">移除</el-button>
            </li>
          </ul>
          <el-input v-model="finalNote" type="textarea" :rows="3" placeholder="作品说明：完成情况、实物/演示情况、未完成部分等" class="block-sm" />
          <div class="actions">
            <el-button type="success" :disabled="finalFiles.length === 0" :loading="saving" @click="submitFinal">提交作品</el-button>
          </div>
        </template>
        <template v-else>
          <el-result icon="success" title="作品已提交，实训完成" :sub-title="record.final_note || ''" />
          <ul class="file-list">
            <li v-for="(f, i) in record.final_files" :key="i"><a :href="f" target="_blank">{{ fileName(f) }}</a></li>
          </ul>
          <el-alert v-if="record.teacher_score !== null && record.teacher_score !== undefined" type="success" :closable="false"
            :title="`教师评分：${record.teacher_score} 分`" :description="record.teacher_comment || ''" />
          <el-alert v-else type="info" :closable="false" title="教师尚未评分，请耐心等待。" />
        </template>
      </el-card>
    </template>

    <!-- 项目编辑弹窗（老师） -->
    <el-dialog v-model="projectVisible" :title="projectForm.id ? '编辑项目' : '新增项目'" width="min(560px, 94vw)">
      <el-form :model="projectForm" label-width="86px">
        <el-form-item label="项目名称"><el-input v-model="projectForm.title" /></el-form-item>
        <el-form-item label="等级">
          <el-select v-model="projectForm.level"><el-option v-for="l in ['A级', 'B级', 'C级']" :key="l" :label="l" :value="l" /></el-select>
        </el-form-item>
        <el-form-item label="来源类型"><el-input v-model="projectForm.source_type" placeholder="如 工程/产业、社会问题" /></el-form-item>
        <el-form-item label="年份"><el-input-number v-model="projectForm.year" :min="2000" :max="2100" /></el-form-item>
        <el-form-item label="核心问题"><el-input v-model="projectForm.description" type="textarea" :rows="4" /></el-form-item>
        <el-form-item label="产出形式"><el-input v-model="projectForm.deliverables" placeholder="设计方案、硬件电路图、程序、报告、作品" /></el-form-item>
        <el-form-item label="排序"><el-input-number v-model="projectForm.sort" :min="1" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="projectVisible = false">取消</el-button>
        <el-button type="primary" @click="saveProject">保存</el-button>
      </template>
    </el-dialog>

    <!-- 记录详情弹窗（老师） -->
    <el-dialog v-model="detailVisible" title="实训记录详情" width="min(680px, 94vw)">
      <template v-if="detailRecord">
        <p><b>{{ detailRecord.student_name }}</b> · {{ detailRecord.project_title }} · 阶段：{{ stageLabel(detailRecord.stage) }}</p>
        <h4>设计方案</h4>
        <p class="readonly-text">{{ detailRecord.design_text || '（未提交）' }}</p>
        <FeedbackView v-if="detailRecord.design_feedback" :feedback="detailRecord.design_feedback" :source="detailRecord.design_source" kind="design" />
        <h4>电路与程序</h4>
        <p class="meta" v-if="detailRecord.circuit_netlist_url">
          预览图：<a :href="detailRecord.circuit_preview_url" target="_blank">打开</a> ·
          源文件：<a :href="detailRecord.circuit_source_url" target="_blank">下载</a> ·
          网表：<a :href="detailRecord.circuit_netlist_url" target="_blank">下载</a>
        </p>
        <p class="readonly-text">{{ detailRecord.circuit_desc || '（未提交）' }}</p>
        <FeedbackView v-if="detailRecord.impl_feedback" :feedback="detailRecord.impl_feedback" :source="detailRecord.impl_source" kind="impl" />
        <h4>作品</h4>
        <ul class="file-list"><li v-for="(f, i) in detailRecord.final_files" :key="i"><a :href="f" target="_blank">{{ fileName(f) }}</a></li></ul>
        <p class="readonly-text">{{ detailRecord.final_note || '' }}</p>
      </template>
    </el-dialog>

    <!-- 评分弹窗（老师） -->
    <el-dialog v-model="scoreVisible" title="作品评分" width="min(440px, 94vw)">
      <el-form label-width="70px">
        <el-form-item label="得分"><el-input-number v-model="scoreForm.score" :min="0" :max="100" /></el-form-item>
        <el-form-item label="评语"><el-input v-model="scoreForm.comment" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="scoreVisible = false">取消</el-button>
        <el-button type="primary" @click="saveScore">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
// 页面逻辑：按登录角色分流——老师（课程归属）看管理页签，学生走四阶段；
// 所有阶段推进都由学生本人点确认，AI 检测按钮只刷新意见区
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { FeedbackView, UploadField } from '../components/PracticeWidgets'
import { courseApi, practiceApi } from '../api'
import { useAuthStore } from '../store/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const courseId = Number(route.params.courseId)

const loading = ref(true)
const loadError = ref('')
const course = ref(null)
const projects = ref([])
const record = ref(null)
const isTeacher = ref(false)
const teacherTab = ref('projects')
const records = ref([])

const designText = ref('')
const implForm = reactive({ circuit_preview_url: '', circuit_source_url: '', circuit_netlist_url: '', circuit_desc: '', code_text: '' })
const finalFiles = ref([])
const finalNote = ref('')
const saving = ref(false)
const reviewing = ref(false)

const uploadHeaders = computed(() => ({ Authorization: `Bearer ${localStorage.getItem('edu_token') || ''}` }))

const stepActive = computed(() => {
  if (!record.value) return 0
  return { design: 1, implement: 2, final: 3, done: 4 }[record.value.stage] ?? 0
})

function stageLabel(s) {
  return { design: '设计方案', implement: '电路与程序', final: '待提交作品', done: '已完成' }[s] || s
}
function levelType(l) { return l === 'A级' ? 'danger' : l === 'B级' ? 'warning' : 'success' }
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }
function fileName(u) { return (u || '').split('/').pop() }

function syncFromRecord() {
  if (!record.value) return
  designText.value = record.value.design_text || ''
  Object.assign(implForm, {
    circuit_preview_url: record.value.circuit_preview_url || '',
    circuit_source_url: record.value.circuit_source_url || '',
    circuit_netlist_url: record.value.circuit_netlist_url || '',
    circuit_desc: record.value.circuit_desc || '',
    code_text: record.value.code_text || ''
  })
  finalFiles.value = [...(record.value.final_files || [])]
  finalNote.value = record.value.final_note || ''
}

async function loadAll() {
  loading.value = true
  try {
    const detail = await courseApi.detail(courseId)
    course.value = detail.course
    if (course.value.kind !== 'practice') { loadError.value = '该课程不是实训课'; return }
    // 老师身份试探：能拉到全班记录即为本课老师/管理员
    if (auth.canManage) {
      try {
        const res = await practiceApi.courseRecords(courseId)
        records.value = res.items || []
        isTeacher.value = true
      } catch { isTeacher.value = false }
    }
    try { projects.value = (await practiceApi.listProjects(courseId)).items || [] } catch { projects.value = [] }
    if (!isTeacher.value) {
      record.value = (await practiceApi.myRecord(courseId)).record
      syncFromRecord()
    }
  } catch (e) {
    loadError.value = e?.response?.data?.detail || '加载失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

async function refreshStudent() {
  record.value = (await practiceApi.myRecord(courseId)).record
  syncFromRecord()
}

async function selectProject(p) {
  try {
    record.value = await practiceApi.selectProject(p.id)
    syncFromRecord()
    ElMessage.success('已选定项目，请填写设计方案')
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '选项目失败')
  }
}

async function submitDesign() {
  if (!designText.value.trim()) return ElMessage.warning('方案内容不能为空')
  saving.value = true
  try { record.value = await practiceApi.submitDesign(record.value.id, designText.value); ElMessage.success('方案已提交') }
  finally { saving.value = false }
}

async function reviewDesign() {
  reviewing.value = true
  try {
    const res = await practiceApi.reviewDesign(record.value.id)
    record.value.design_feedback = res.feedback
    record.value.design_source = res.source
    ElMessage.success('AI 检测完成，意见仅供参考，是否确认由你决定')
  } finally { reviewing.value = false }
}

async function confirmDesign() {
  await ElMessageBox.confirm('确认设计方案无误？确认后进入电路与程序阶段。', '确认', { type: 'info' })
  record.value = await practiceApi.confirmDesign(record.value.id)
  syncFromRecord()
  ElMessage.success('已进入电路与程序阶段')
}

async function submitImplement() {
  if (!implForm.circuit_preview_url || !implForm.circuit_source_url || !implForm.circuit_netlist_url)
    return ElMessage.warning('三件套（预览图/源文件/网表）需全部上传')
  if (!implForm.code_text.trim()) return ElMessage.warning('C 代码不能为空')
  saving.value = true
  try { record.value = await practiceApi.submitImplement(record.value.id, { ...implForm }); ElMessage.success('已提交') }
  finally { saving.value = false }
}

async function reviewImplement() {
  reviewing.value = true
  try {
    const res = await practiceApi.reviewImplement(record.value.id)
    record.value.impl_feedback = res.feedback
    record.value.impl_source = res.source
    ElMessage.success('AI 检测完成')
  } finally { reviewing.value = false }
}

async function confirmImplement() {
  await ElMessageBox.confirm('确认电路与程序无误？确认后进入作品提交阶段。', '确认', { type: 'info' })
  record.value = await practiceApi.confirmImplement(record.value.id)
  syncFromRecord()
  ElMessage.success('已进入作品提交阶段')
}

function onFinalFileSuccess(res) {
  if (res?.url) { finalFiles.value.push(res.url); ElMessage.success('上传成功') }
}
function onUploadError() { ElMessage.error('上传失败，请重试') }

async function submitFinal() {
  saving.value = true
  try {
    record.value = await practiceApi.submitFinal(record.value.id, { files: finalFiles.value, note: finalNote.value })
    ElMessage.success('作品已提交，实训完成')
  } finally { saving.value = false }
}

// ---------- 老师：项目管理 ----------
const projectVisible = ref(false)
const projectForm = reactive({ id: null, title: '', level: 'B级', source_type: '', year: 2025, description: '', deliverables: '', sort: 1 })
function openProject(row) {
  if (row) Object.assign(projectForm, { ...row })
  else Object.assign(projectForm, { id: null, title: '', level: 'B级', source_type: '', year: 2025, description: '', deliverables: '', sort: projects.value.length + 1 })
  projectVisible.value = true
}
async function saveProject() {
  if (!projectForm.title) return ElMessage.warning('项目名称必填')
  const payload = { ...projectForm }
  delete payload.id
  if (projectForm.id) await practiceApi.updateProject(projectForm.id, payload)
  else await practiceApi.createProject(courseId, payload)
  projectVisible.value = false
  projects.value = (await practiceApi.listProjects(courseId)).items || []
  ElMessage.success('已保存')
}
async function removeProject(row) {
  await ElMessageBox.confirm(`确认删除项目「${row.title}」？`, '提示', { type: 'warning' })
  await practiceApi.removeProject(row.id)
  projects.value = (await practiceApi.listProjects(courseId)).items || []
  ElMessage.success('已删除')
}

// ---------- 老师：详情与评分 ----------
const detailVisible = ref(false)
const detailRecord = ref(null)
function openRecordDetail(row) { detailRecord.value = row; detailVisible.value = true }
const scoreVisible = ref(false)
const scoreForm = reactive({ rid: null, score: 85, comment: '' })
function openScore(row) {
  Object.assign(scoreForm, { rid: row.id, score: row.teacher_score ?? 85, comment: row.teacher_comment || '' })
  scoreVisible.value = true
}
async function saveScore() {
  await practiceApi.scoreRecord(scoreForm.rid, { score: scoreForm.score, comment: scoreForm.comment })
  scoreVisible.value = false
  records.value = (await practiceApi.courseRecords(courseId)).items || []
  ElMessage.success('评分已保存')
}

onMounted(loadAll)
</script>



<style scoped>
.practice-page { max-width: 1080px; margin: 0 auto; }
.page-title { font-size: 18px; font-weight: 600; }
.block { margin-top: 18px; }
.block-sm { margin-top: 12px; }
.steps { padding: 10px 0 2px; }
.project-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 14px; }
.project-card.selected { border-color: var(--el-color-success); box-shadow: 0 0 0 1px var(--el-color-success); }
.p-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
.p-desc { line-height: 1.7; font-size: 14px; min-height: 66px; }
.meta { color: var(--el-text-color-secondary); font-size: 13px; }
.actions { margin-top: 14px; display: flex; gap: 10px; flex-wrap: wrap; }
.readonly-text { white-space: pre-wrap; line-height: 1.8; }
.head-tag { margin-left: 10px; }
.code-input :deep(textarea) { font-family: Consolas, Menlo, monospace; }
.code-view { font-family: Consolas, Menlo, monospace; white-space: pre-wrap; }
.file-list { list-style: none; padding: 0; margin: 10px 0; }
.file-list li { display: flex; gap: 8px; align-items: center; line-height: 2; }
.row-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; }
</style>
