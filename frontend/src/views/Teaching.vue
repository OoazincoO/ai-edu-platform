<!-- 页面用途：作业及考试（独立模块）——收录账号所参加课程内的全部作业与考试；
     教师：布置作业/批改（可调 AI 批改建议）、组卷/成绩；学生：提交作业、参加考试、课程知识评估 -->
<template>
  <div class="page">
    <div class="teach-head">
      <p class="eyebrow">{{ auth.canManage ? '教师工作台' : '学生学习中心' }}</p>
      <h2 class="teach-title">作业、考试与知识评估</h2>
      <p class="teach-sub">{{ auth.canManage ? '布置作业与考试、选定批改方式，学生提交后在这里批改与查成绩。' : '选择对应课程，交作业、参加考试，学完后生成你的课程知识评估。' }}</p>
    </div>
    <el-alert type="info" :closable="false" class="scope-note"
      title="本模块收录你所参加课程内的全部作业与考试：学生看到自己已参加课程的作业与考试，教师管理自己名下课程的作业与考试。" />
    <el-alert v-if="courseFilter" type="success" class="scope-note" style="margin-top:10px"
      :title="`正在查看课程「${filterCourseName}」的作业与考试（从课程页跳转而来）`" closable @close="courseFilter = null" />

    <!-- ============ 教师 / 管理员 ============ -->
    <el-tabs v-if="auth.canManage" v-model="tab" class="seg-tabs">
      <el-tab-pane label="作业管理" name="t-assign">
        <div class="bar"><el-button type="primary" @click="openAssignEditor()">布置作业</el-button></div>
        <el-table :data="filteredAssignments" v-loading="loading" stripe>
          <el-table-column prop="title" label="作业" min-width="160" />
          <el-table-column prop="course_title" label="课程" min-width="130" />
          <el-table-column label="批改方式" width="118"><template #default="{ row }"><el-tag size="small" :type="row.grading_mode === 'ai' ? 'success' : 'info'">{{ row.grading_mode === 'ai' ? 'AI 自动批改' : '教师手动批改' }}</el-tag></template></el-table-column>
          <el-table-column label="截止" width="170"><template #default="{ row }">{{ fmtTime(row.deadline) || '不限期' }}</template></el-table-column>
          <el-table-column label="提交/批改" width="110"><template #default="{ row }">{{ row.submission_count || 0 }} / {{ row.graded_count || 0 }}</template></el-table-column>
          <el-table-column label="状态" width="80"><template #default="{ row }">{{ row.status === 1 ? '已发布' : '草稿' }}</template></el-table-column>
          <el-table-column label="操作" width="220">
            <template #default="{ row }">
              <el-button size="small" @click="openSubmissions(row)">提交名单</el-button>
              <el-button size="small" @click="openAssignEditor(row)">编辑</el-button>
              <el-button size="small" type="danger" @click="removeAssign(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="考试管理" name="t-exam">
        <div class="bar"><el-button type="primary" @click="openExamEditor()">新建考试</el-button></div>
        <el-table :data="filteredExams" v-loading="loading" stripe>
          <el-table-column prop="title" label="考试" min-width="160" />
          <el-table-column prop="course_title" label="课程" min-width="130" />
          <el-table-column label="题量/总分" width="110"><template #default="{ row }">{{ row.question_count }} 题 / {{ row.total_score }} 分</template></el-table-column>
          <el-table-column label="截止" width="170"><template #default="{ row }">{{ fmtTime(row.deadline) || '不限期' }}</template></el-table-column>
          <el-table-column label="已考" width="70"><template #default="{ row }">{{ row.attempt_count || 0 }}</template></el-table-column>
          <el-table-column label="状态" width="80"><template #default="{ row }">{{ row.status === 1 ? '已发布' : '草稿' }}</template></el-table-column>
          <el-table-column label="操作" width="220">
            <template #default="{ row }">
              <el-button size="small" @click="openAttempts(row)">成绩</el-button>
              <el-button size="small" @click="openExamEditor(row)">编辑</el-button>
              <el-button size="small" type="danger" @click="removeExam(row)">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
    </el-tabs>

    <!-- ============ 学生 ============ -->
    <el-tabs v-else v-model="tab" class="seg-tabs">
      <el-tab-pane label="我的作业" name="s-assign">
        <el-table :data="filteredAssignments" v-loading="loading" stripe>
          <el-table-column prop="title" label="作业" min-width="160" />
          <el-table-column prop="course_title" label="课程" min-width="130" />
          <el-table-column label="批改方式" width="118"><template #default="{ row }"><el-tag size="small" :type="row.grading_mode === 'ai' ? 'success' : 'info'">{{ row.grading_mode === 'ai' ? 'AI 自动批改' : '教师手动批改' }}</el-tag></template></el-table-column>
          <el-table-column label="截止" width="170"><template #default="{ row }">{{ fmtTime(row.deadline) || '不限期' }}</template></el-table-column>
          <el-table-column label="我的状态" width="150">
            <template #default="{ row }">
              <el-tag :type="row.my_status === '已批改' ? 'success' : row.my_status === '待批改' ? 'warning' : 'info'">{{ row.my_status }}</el-tag>
              <span v-if="row.my_status === '已批改'"> {{ row.my_score }} 分</span>
              <el-tag v-if="row.my_is_late" type="danger" size="small">迟交</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="120">
            <template #default="{ row }">
              <el-button size="small" type="primary" @click="openSubmit(row)">{{ row.my_status === '已批改' ? '查看' : '提交作业' }}</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="我的考试" name="s-exam">
        <el-table :data="filteredExams" v-loading="loading" stripe>
          <el-table-column prop="title" label="考试" min-width="160" />
          <el-table-column prop="course_title" label="课程" min-width="130" />
          <el-table-column label="题量/总分" width="110"><template #default="{ row }">{{ row.question_count }} 题 / {{ row.total_score }} 分</template></el-table-column>
          <el-table-column label="截止" width="170"><template #default="{ row }">{{ fmtTime(row.deadline) || '不限期' }}</template></el-table-column>
          <el-table-column label="我的成绩" width="110"><template #default="{ row }">{{ row.attempted ? row.my_score + ' 分' : '未参加' }}</template></el-table-column>
          <el-table-column label="操作" width="120">
            <template #default="{ row }">
              <el-button size="small" type="primary" @click="router.push(`/teaching/exam/${row.id}`)">{{ row.attempted ? '查看复盘' : '进入考试' }}</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <el-tab-pane label="课程知识评估" name="s-assess">
        <p class="hint">学完一门课程的全部章节后，可生成 AI 课程知识评估：综合你的考试成绩、作业批改、章节完成与实训表现（如有），给出掌握度与薄弱点。</p>
        <el-card v-for="c in filteredCourses" :key="c.course_id" class="assess-card" shadow="hover">
          <div class="assess-head">
            <b>{{ c.course_title || ('课程 ' + c.course_id) }}</b>
            <span>
              <el-button size="small" @click="viewAssessment(c)">查看评估</el-button>
              <el-button size="small" type="primary" :loading="assessLoading === c.course_id" @click="genAssessment(c)">生成 / 重新生成</el-button>
            </span>
          </div>
          <div v-if="assessments[c.course_id]" class="assess-body">
            <div class="assess-score">
              <span class="big">{{ assessments[c.course_id].mastery_score }}</span> 分 · {{ assessments[c.course_id].level }}
              <el-tag size="small" :type="assessments[c.course_id].source === 'llm' ? 'success' : 'info'">{{ assessments[c.course_id].source === 'llm' ? '真实大模型评估' : '规则评估' }}</el-tag>
            </div>
            <p>{{ assessments[c.course_id].summary }}</p>
            <template v-if="assessments[c.course_id].sources?.practice">
              <p class="src-line"><b>总分构成：</b>
                考试 {{ srcText(assessments[c.course_id].sources.exam) }}（权重 {{ wpct(assessments[c.course_id].sources.exam.weight) }}） ·
                作业 {{ srcText(assessments[c.course_id].sources.assignment) }}（权重 {{ wpct(assessments[c.course_id].sources.assignment.weight) }}） ·
                章节完成 {{ assessments[c.course_id].sources.chapters.score }}%（权重 {{ wpct(assessments[c.course_id].sources.chapters.weight) }}） ·
                实训 {{ assessments[c.course_id].sources.practice.score }} 分（权重 {{ wpct(assessments[c.course_id].sources.practice.weight) }}）
              </p>
              <div class="practice-box">
                <p><b>实训表现</b>
                  <el-tag size="small" :type="assessments[c.course_id].sources.practice.finished ? 'success' : 'warning'">{{ assessments[c.course_id].sources.practice.finished ? '已完成' : '进行中' }}</el-tag>
                </p>
                <p>项目：{{ assessments[c.course_id].sources.practice.project_title || '—' }} ·
                  当前阶段：{{ assessments[c.course_id].sources.practice.stage_label }} ·
                  进度：{{ assessments[c.course_id].sources.practice.progress }}%</p>
                <p v-if="assessments[c.course_id].sources.practice.scored_by_teacher">教师评分：{{ assessments[c.course_id].sources.practice.teacher_score }} 分<span v-if="assessments[c.course_id].sources.practice.teacher_comment"> · 评语：{{ assessments[c.course_id].sources.practice.teacher_comment }}</span></p>
                <p v-else>教师尚未评分，实训分按进度折算为 {{ assessments[c.course_id].sources.practice.score }} 分</p>
              </div>
            </template>
            <div v-for="cm in assessments[c.course_id].chapter_mastery" :key="cm.chapter" class="cm-row">
              <span class="cm-name">{{ cm.chapter }}</span>
              <el-progress :percentage="cm.score" :stroke-width="10" class="cm-bar" />
            </div>
            <p v-if="assessments[c.course_id].weaknesses?.length"><b>薄弱点：</b>{{ assessments[c.course_id].weaknesses.join('、') }}</p>
            <p v-if="assessments[c.course_id].suggestions?.length"><b>建议：</b>{{ assessments[c.course_id].suggestions.join('；') }}</p>
          </div>
        </el-card>
        <el-empty v-if="myCourses.length === 0" description="还没有参加中的课程" />
      </el-tab-pane>
    </el-tabs>

    <!-- 作业编辑弹窗 -->
    <el-dialog v-model="assignEditor.visible" :title="assignEditor.form.id ? '编辑作业' : '布置作业'" width="min(620px, 94vw)">
      <el-form label-width="76px">
        <el-form-item label="课程"><el-select v-model="assignEditor.form.course_id" style="width:100%"><el-option v-for="c in courseOptions" :key="c.id" :label="c.title" :value="c.id" /></el-select></el-form-item>
        <el-form-item label="标题"><el-input v-model="assignEditor.form.title" /></el-form-item>
        <el-form-item label="要求"><el-input v-model="assignEditor.form.content" type="textarea" :rows="4" /></el-form-item>
        <el-form-item label="截止"><el-date-picker v-model="assignEditor.form.deadline" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" style="width:100%" /></el-form-item>
        <el-form-item label="满分"><el-input-number v-model="assignEditor.form.total_score" :min="1" :max="1000" /></el-form-item>
        <el-form-item label="批改方式">
          <el-radio-group v-model="assignEditor.form.grading_mode"><el-radio :value="'ai'">AI 自动批改</el-radio><el-radio :value="'manual'">教师手动批改</el-radio></el-radio-group>
          <p class="hint">AI 自动批改：学生提交后立即由 AI 打分，教师可再终审改分；教师手动批改：提交后等教师打分，批改时可向 AI 索要建议分。</p>
        </el-form-item>
        <el-form-item label="状态"><el-radio-group v-model="assignEditor.form.status"><el-radio :value="1">发布</el-radio><el-radio :value="0">草稿</el-radio></el-radio-group></el-form-item>
      </el-form>
      <template #footer><el-button @click="assignEditor.visible = false">取消</el-button><el-button type="primary" @click="saveAssign">保存</el-button></template>
    </el-dialog>

    <!-- 提交名单 + 批改弹窗 -->
    <el-dialog v-model="subsDialog.visible" title="提交名单" width="min(760px, 96vw)">
      <el-table :data="subsDialog.items" stripe>
        <el-table-column prop="student_name" label="学生" width="110" />
        <el-table-column label="提交时间" width="170"><template #default="{ row }">{{ fmtTime(row.submitted_at) }}</template></el-table-column>
        <el-table-column label="状态" width="110"><template #default="{ row }">{{ row.status }}<el-tag v-if="row.is_late" type="danger" size="small">迟交</el-tag></template></el-table-column>
        <el-table-column label="得分" width="80"><template #default="{ row }">{{ row.score ?? '—' }}</template></el-table-column>
        <el-table-column label="操作" width="100"><template #default="{ row }"><el-button size="small" type="primary" @click="openGrade(row)">批改</el-button></template></el-table-column>
      </el-table>
    </el-dialog>
    <el-dialog v-model="gradeDialog.visible" title="批改作业" width="min(640px, 94vw)">
      <p class="sub-content">{{ gradeDialog.sub?.content }}</p>
      <el-alert v-if="subsDialog.assignment?.grading_mode === 'ai'" type="success" :closable="false" style="margin-bottom:10px"
        title="这份作业是 AI 自动批改：分数与评语已由 AI 给出，你可以直接改分终审。" />
      <el-form label-width="76px">
        <el-form-item v-if="subsDialog.assignment?.grading_mode !== 'ai'" label="AI 批改">
          <el-button :loading="gradeDialog.aiLoading" @click="runAiGrade">AI 自动批改（给建议）</el-button>
          <el-tag v-if="gradeDialog.source" size="small" :type="gradeDialog.source === 'llm' ? 'success' : 'info'">{{ gradeDialog.source === 'llm' ? '真实大模型' : '规则模拟' }}</el-tag>
        </el-form-item>
        <el-form-item label="分数"><el-input-number v-model="gradeDialog.score" :min="0" :max="1000" /></el-form-item>
        <el-form-item label="评语"><el-input v-model="gradeDialog.comment" type="textarea" :rows="4" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="gradeDialog.visible = false">取消</el-button><el-button type="primary" @click="saveGrade">确认落分</el-button></template>
    </el-dialog>

    <!-- 考试编辑弹窗 -->
    <el-dialog v-model="examEditor.visible" :title="examEditor.form.id ? '编辑考试' : '新建考试'" width="min(760px, 96vw)">
      <el-form label-width="76px">
        <el-form-item label="课程"><el-select v-model="examEditor.form.course_id" style="width:100%"><el-option v-for="c in courseOptions" :key="c.id" :label="c.title" :value="c.id" /></el-select></el-form-item>
        <el-form-item label="标题"><el-input v-model="examEditor.form.title" /></el-form-item>
        <el-form-item label="说明"><el-input v-model="examEditor.form.description" type="textarea" :rows="2" /></el-form-item>
        <el-form-item label="时长(分)"><el-input-number v-model="examEditor.form.duration_minutes" :min="0" :max="600" /><span class="hint"> 0 表示不限时</span></el-form-item>
        <el-form-item label="截止"><el-date-picker v-model="examEditor.form.deadline" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" placeholder="不选表示不限期" style="width:100%" /></el-form-item>
        <el-form-item label="状态"><el-radio-group v-model="examEditor.form.status"><el-radio :value="1">发布</el-radio><el-radio :value="0">草稿</el-radio></el-radio-group></el-form-item>
      </el-form>
      <div v-for="(q, qi) in examEditor.form.questions" :key="qi" class="q-box">
        <div class="q-head">
          <b>第 {{ qi + 1 }} 题</b>
          <el-select v-model="q.qtype" size="small" style="width:110px" @change="onQtypeChange(q)">
            <el-option label="单选" value="single" /><el-option label="多选" value="multiple" /><el-option label="判断" value="judge" />
          </el-select>
          <span>分值 <el-input-number v-model="q.score" size="small" :min="1" :max="100" controls-position="right" /></span>
          <el-button size="small" type="danger" @click="examEditor.form.questions.splice(qi, 1)">删除题目</el-button>
        </div>
        <el-input v-model="q.content" type="textarea" :rows="2" placeholder="题干" />
        <div v-if="q.qtype !== 'judge'" class="q-opts">
          <div v-for="(opt, oi) in q.options" :key="oi" class="q-opt">
            <el-checkbox :model-value="q.answer.includes(oi)" @change="(v) => toggleAnswer(q, oi, v)">{{ 'ABCD'[oi] }}</el-checkbox>
            <el-input v-model="q.options[oi]" size="small" placeholder="选项内容" />
            <el-button size="small" @click="q.options.splice(oi, 1)">删</el-button>
          </div>
          <el-button size="small" @click="q.options.push('')">加选项</el-button>
          <span class="hint">勾选即正确答案（单选只能勾一个）</span>
        </div>
        <div v-else class="q-opts">
          <el-radio-group v-model="q.answer[0]">
            <el-radio :value="0">正确</el-radio><el-radio :value="1">错误</el-radio>
          </el-radio-group>
          <span class="hint">选择正确答案</span>
        </div>
      </div>
      <el-button @click="addQuestion">＋ 添加题目</el-button>
      <template #footer><el-button @click="examEditor.visible = false">取消</el-button><el-button type="primary" @click="saveExam">保存考试</el-button></template>
    </el-dialog>

    <!-- 成绩弹窗 -->
    <el-dialog v-model="attemptsDialog.visible" title="考试成绩" width="min(620px, 94vw)">
      <el-table :data="attemptsDialog.items" stripe>
        <el-table-column prop="student_name" label="学生" />
        <el-table-column label="得分"><template #default="{ row }">{{ row.score }} / {{ attemptsDialog.total }}</template></el-table-column>
        <el-table-column label="交卷时间"><template #default="{ row }">{{ fmtTime(row.submitted_at) }}</template></el-table-column>
      </el-table>
    </el-dialog>

    <!-- 学生提交弹窗 -->
    <el-dialog v-model="submitDialog.visible" :title="submitDialog.title" width="min(640px, 94vw)">
      <p class="sub-content">{{ submitDialog.requirement }}</p>
      <template v-if="submitDialog.graded">
        <el-alert type="success" :closable="false" :title="`已批改：${submitDialog.score} 分`" />
        <p class="sub-content">我的提交：{{ submitDialog.myContent }}</p>
        <p class="sub-content">教师评语：{{ submitDialog.comment || '—' }}</p>
      </template>
      <el-form v-else label-width="76px">
        <el-form-item label="正文"><el-input v-model="submitDialog.content" type="textarea" :rows="8" placeholder="粘贴你的作业内容（代码或文字）" /></el-form-item>
        <el-form-item label="附件链接"><el-input v-model="submitDialog.attachment_url" placeholder="可选" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="submitDialog.visible = false">关闭</el-button>
        <el-button v-if="!submitDialog.graded" type="primary" @click="saveSubmit">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { courseApi, teachingApi } from '../api'
import { useAuthStore } from '../store/auth'

const router = useRouter()
const route = useRoute()
// 课程页「本课作业与考试」跳转通道带来的课程筛选（/teaching?course_id=）：只看该课的作业与考试，可关横幅清除
const courseFilter = ref(route.query.course_id ? Number(route.query.course_id) : null)
const filteredAssignments = computed(() => courseFilter.value ? assignments.value.filter((a) => a.course_id === courseFilter.value) : assignments.value)
const filteredExams = computed(() => courseFilter.value ? exams.value.filter((e) => e.course_id === courseFilter.value) : exams.value)
const filteredCourses = computed(() => courseFilter.value ? myCourses.value.filter((c) => c.course_id === courseFilter.value) : myCourses.value)
const filterCourseName = computed(() => {
  const hit = assignments.value.find((a) => a.course_id === courseFilter.value) || exams.value.find((e) => e.course_id === courseFilter.value)
  const mc = myCourses.value.find((c) => c.course_id === courseFilter.value)
  return (hit && hit.course_title) || (mc && mc.course_title) || '该课程'
})
const auth = useAuthStore()
const tab = ref(auth.canManage ? 't-assign' : 's-assign')
// 从课程页/通知跳转时按 tab 参数定位页签（assign/exam/assess）
{
  const want = route.query.tab
  const map = auth.canManage
    ? { assign: 't-assign', exam: 't-exam' }
    : { assign: 's-assign', exam: 's-exam', assess: 's-assess' }
  if (want && map[want]) tab.value = map[want]
}
const loading = ref(false)
const assignments = ref([])
const exams = ref([])
const courseOptions = ref([])
const myCourses = ref([])
const assessments = reactive({})
const assessLoading = ref(null)

function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }
function errMsg(e) { return e?.response?.data?.detail || '操作失败，请稍后重试' }

async function loadAll() {
  loading.value = true
  try {
    assignments.value = (await teachingApi.listAssignments()).items || []
    exams.value = (await teachingApi.listExams()).items || []
  } catch (e) { ElMessage.error(errMsg(e)) } finally { loading.value = false }
}

/* ---------- 作业（教师） ---------- */
const assignEditor = reactive({ visible: false, form: {} })
function openAssignEditor(row) {
  assignEditor.form = row
    ? { id: row.id, course_id: row.course_id, title: row.title, content: row.content || '', deadline: row.deadline || null, total_score: row.total_score || 100, status: row.status, grading_mode: row.grading_mode || 'manual' }
    : { course_id: courseOptions.value[0]?.id, title: '', content: '', deadline: null, total_score: 100, status: 1, grading_mode: 'manual' }
  assignEditor.visible = true
}
async function saveAssign() {
  try {
    const f = { ...assignEditor.form }
    if (f.id) await teachingApi.updateAssignment(f.id, f)
    else await teachingApi.createAssignment(f)
    ElMessage.success('已保存')
    assignEditor.visible = false
    loadAll()
  } catch (e) { ElMessage.error(errMsg(e)) }
}
async function removeAssign(row) {
  await ElMessageBox.confirm(`删除作业「${row.title}」及其全部提交？`, '确认', { type: 'warning' })
  await teachingApi.removeAssignment(row.id)
  loadAll()
}

const subsDialog = reactive({ visible: false, items: [], assignment: null })
async function openSubmissions(row) {
  subsDialog.assignment = row
  subsDialog.items = (await teachingApi.listSubmissions(row.id)).items || []
  subsDialog.visible = true
}
const gradeDialog = reactive({ visible: false, sub: null, score: 0, comment: '', source: '', aiLoading: false })
function openGrade(sub) {
  gradeDialog.sub = sub
  gradeDialog.score = sub.score ?? 0
  gradeDialog.comment = sub.comment || ''
  gradeDialog.source = ''
  gradeDialog.visible = true
}
async function runAiGrade() {
  gradeDialog.aiLoading = true
  try {
    const r = await teachingApi.aiGradeSubmission(gradeDialog.sub.id)
    gradeDialog.score = r.suggested_score
    gradeDialog.comment = r.comment
    gradeDialog.source = r.source
    ElMessage.success('AI 已给出建议分与评语，确认后落分')
  } catch (e) { ElMessage.error(errMsg(e)) } finally { gradeDialog.aiLoading = false }
}
async function saveGrade() {
  try {
    await teachingApi.gradeSubmission(gradeDialog.sub.id, { score: gradeDialog.score, comment: gradeDialog.comment })
    ElMessage.success('已落分')
    gradeDialog.visible = false
    if (subsDialog.assignment) openSubmissions(subsDialog.assignment)
    loadAll()
  } catch (e) { ElMessage.error(errMsg(e)) }
}

/* ---------- 考试（教师） ---------- */
const examEditor = reactive({ visible: false, form: {} })
function blankQuestion() { return { qtype: 'single', content: '', options: ['', ''], answer: [], score: 5 } }
function addQuestion() { examEditor.form.questions.push(blankQuestion()) }
function onQtypeChange(q) { q.answer = []; if (q.qtype === 'judge') q.options = ['正确', '错误'] }
function toggleAnswer(q, oi, v) {
  if (q.qtype === 'single') q.answer = v ? [oi] : []
  else if (v) q.answer = [...new Set([...q.answer, oi])]
  else q.answer = q.answer.filter((x) => x !== oi)
}
function openExamEditor(row) {
  if (!row) {
    examEditor.form = { course_id: courseOptions.value[0]?.id, title: '', description: '', duration_minutes: 0, deadline: null, status: 1, questions: [blankQuestion()] }
    examEditor.visible = true
    return
  }
  teachingApi.examDetail(row.id).then((d) => {
    examEditor.form = { id: d.id, course_id: d.course_id, title: d.title, description: d.description || '', duration_minutes: d.duration_minutes || 0, deadline: d.deadline || null, status: d.status, questions: d.questions.map((q) => ({ qtype: q.qtype, content: q.content, options: [...q.options], answer: [...(q.answer || [])], score: q.score })) }
    examEditor.visible = true
  }).catch((e) => ElMessage.error(errMsg(e)))
}
async function saveExam() {
  try {
    const f = { ...examEditor.form }
    if (f.id) await teachingApi.updateExam(f.id, f)
    else await teachingApi.createExam(f)
    ElMessage.success('已保存')
    examEditor.visible = false
    loadAll()
  } catch (e) { ElMessage.error(errMsg(e)) }
}
async function removeExam(row) {
  await ElMessageBox.confirm(`删除考试「${row.title}」及其全部成绩？`, '确认', { type: 'warning' })
  await teachingApi.removeExam(row.id)
  loadAll()
}
const attemptsDialog = reactive({ visible: false, items: [], total: 0 })
async function openAttempts(row) {
  const r = await teachingApi.listAttempts(row.id)
  attemptsDialog.items = r.items || []
  attemptsDialog.total = r.total_score || 0
  attemptsDialog.visible = true
}

/* ---------- 作业（学生） ---------- */
const submitDialog = reactive({ visible: false, aid: null, title: '', requirement: '', content: '', attachment_url: '', graded: false, score: null, comment: '', myContent: '' })
async function openSubmit(row) {
  submitDialog.aid = row.id
  submitDialog.title = row.title
  submitDialog.requirement = row.content || ''
  submitDialog.graded = row.my_status === '已批改'
  submitDialog.score = row.my_score
  try {
    const d = await teachingApi.assignmentDetail(row.id)
    const sub = d.my_submission
    submitDialog.content = sub?.content || ''
    submitDialog.attachment_url = sub?.attachment_url || ''
    submitDialog.myContent = sub?.content || ''
    submitDialog.comment = sub?.comment || ''
  } catch { /* 忽略 */ }
  submitDialog.visible = true
}
async function saveSubmit() {
  try {
    const res = await teachingApi.submitAssignment(submitDialog.aid, { content: submitDialog.content, attachment_url: submitDialog.attachment_url || null })
    ElMessage.success(res?.status === '已批改' ? '已提交，AI 已自动批改，去列表看分数' : '已提交')
    submitDialog.visible = false
    loadAll()
  } catch (e) { ElMessage.error(errMsg(e)) }
}

/* ---------- 课程知识评估（学生） ---------- */
function wpct(w) { return `${Math.round((w ?? 0) * 100)}%` }
function srcText(s) { return s && typeof s.score === 'number' ? `${s.score} 分` : '暂无数据（不计入）' }
async function genAssessment(c) {
  assessLoading.value = c.course_id
  try {
    assessments[c.course_id] = await teachingApi.generateAssessment(c.course_id)
    ElMessage.success('评估已生成')
  } catch (e) { ElMessage.error(errMsg(e)) } finally { assessLoading.value = null }
}
async function viewAssessment(c, silent = false) {
  try {
    const as = await teachingApi.getAssessment(c.course_id)
    if (as && typeof as.mastery_score === 'number') assessments[c.course_id] = as
    else if (!silent) ElMessage.info('尚未生成评估，点「生成」试试（需学完全部章节）')
  } catch { if (!silent) ElMessage.info('尚未生成评估，点「生成」试试（需学完全部章节）') }
}

onMounted(async () => {
  loadAll()
  try {
    const res = await courseApi.list({ page: 1, size: 100 })
    courseOptions.value = res.items || res || []
  } catch { /* 忽略 */ }
  if (!auth.canManage) {
    try { myCourses.value = await courseApi.myLearning() } catch { /* 忽略 */ }
    myCourses.value.forEach((c) => viewAssessment(c, true))
  }
})
</script>

<style scoped>
.teach-head { margin: 4px 0 16px; }
.eyebrow { color: #0071e3; font-weight: 600; font-size: 13.5px; margin: 0 0 6px; }
.teach-title { margin: 0 0 6px; font-size: 30px; font-weight: 700; letter-spacing: -0.02em; color: #1d1d1f; }
.teach-sub { margin: 0; color: #6e6e73; font-size: 14.5px; }
.seg-tabs :deep(.el-tabs__header) { margin: 0 0 18px; }
.seg-tabs :deep(.el-tabs__nav-wrap::after) { display: none; }
.seg-tabs :deep(.el-tabs__nav) { background: rgba(0, 0, 0, 0.05); border: none; border-radius: 999px; padding: 4px; }
.seg-tabs :deep(.el-tabs__item) { border-radius: 999px; padding: 0 22px; height: 36px; line-height: 36px; color: #6e6e73; font-size: 14.5px; }
.seg-tabs :deep(.el-tabs__item.is-active) { background: #fff; color: #1d1d1f; font-weight: 600; box-shadow: 0 1px 4px rgba(0, 0, 0, 0.14); }
.seg-tabs :deep(.el-tabs__active-bar) { display: none; }
.scope-note { margin-bottom: 14px; }
.bar { margin-bottom: 12px; }
.hint { color: #909399; font-size: 13px; }
.sub-content { white-space: pre-wrap; background: #f7f8fa; padding: 10px 12px; border-radius: 8px; }
.q-box { border: 1px solid #e4e7ed; border-radius: 10px; padding: 12px; margin-bottom: 12px; }
.q-head { display: flex; gap: 12px; align-items: center; margin-bottom: 8px; flex-wrap: wrap; }
.q-opts { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.q-opt { display: flex; gap: 8px; align-items: center; }
.assess-card { margin-bottom: 12px; }
.assess-head { display: flex; justify-content: space-between; align-items: center; }
.assess-body { margin-top: 10px; }
.assess-score .big { font-size: 30px; font-weight: 700; color: #0071e3; }
.src-line { font-size: 13px; color: #606266; }
.practice-box { background: #f5f7fa; border-radius: 6px; padding: 8px 12px; margin: 8px 0; font-size: 13px; }
.practice-box p { margin: 4px 0; }
.cm-row { display: flex; align-items: center; gap: 10px; margin: 4px 0; }
.cm-name { width: 220px; font-size: 13px; color: #606266; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.cm-bar { flex: 1; }
</style>
