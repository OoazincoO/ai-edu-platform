<!-- 页面用途：课程详情页，展示课程信息、讲师、目录与评论，支持收藏、开始学习、付费课程模拟支付下单 -->
<template>
  <div class="page" v-loading="loading">
    <el-button link :icon="ArrowLeft" @click="router.back()">返回</el-button>
    <template v-if="course">
      <el-card class="head">
        <el-row :gutter="20">
          <el-col :xs="24" :sm="15">
            <h2 class="title">{{ course.title }}</h2>
            <div class="tags">
              <el-tag>{{ course.category }}</el-tag>
              <el-tag type="info">{{ course.tech_system || '-' }}</el-tag>
              <el-tag type="info">{{ course.direction || '-' }}</el-tag>
              <el-tag type="warning">{{ course.level || '-' }}</el-tag>
              <el-tag v-if="course.kind === 'practice'" type="primary">实训课</el-tag>
              <el-tag v-if="course.enroll_mode === 'redeem'" type="warning">兑换码课程</el-tag>
              <el-tag v-else :type="course.is_free ? 'success' : 'danger'">{{ course.is_free ? '免费' : '¥' + course.price }}</el-tag>
              <el-tag v-if="course.status === 0" type="danger">已下架</el-tag>
            </div>
            <el-rate :model-value="course.rating" disabled allow-half show-score :score-template="course.rating ? String(course.rating) : '暂无评分'" />
            <p class="meta">{{ course.learner_count }} 人在学</p>
            <p class="intro">{{ course.intro || '暂无简介' }}</p>
            <p class="status-row"><span :class="['status-pill', (learnRecord || course.is_free) ? 'ok' : 'lock']">{{ learnRecord ? `✓ 已开始学习 · 已完成 ${doneCount}/${chapters.length} 章` : course.enroll_mode === 'redeem' ? '兑换码课程 · 输入老师提供的兑换码报名' : course.is_free ? '✓ 免费课程 · 已开放' : '付费课程 · 购买后解锁视频与讲义' }}</span></p>
            <div class="actions">
              <template v-if="!learnRecord && course.enroll_mode === 'redeem'">
                <el-input v-model="redeemCode" placeholder="输入课程兑换码" size="large" style="width:240px" @keyup.enter="doRedeem" />
                <el-button type="primary" size="large" :loading="redeemBusy" @click="doRedeem">兑换报名</el-button>
              </template>
              <el-button v-else-if="!learnRecord" type="primary" size="large" @click="startLearning">
                {{ course.is_free ? '开始学习' : '下单并开始学习' }}
              </el-button>
              <el-button v-else type="success" size="large" disabled>已开始学习（进度 {{ learnRecord.progress }}%）</el-button>
              <el-button size="large" :type="isFavorite ? 'warning' : 'default'" @click="toggleFav">
                <el-icon><Star /></el-icon>{{ isFavorite ? '已收藏' : '收藏' }}
              </el-button>
              <el-button size="large" type="primary" plain @click="router.push({ path: '/ai/chat', query: { course_id: id } })">向 AI 提问</el-button>
              <el-button v-if="hasTeachAccess" size="large" type="success" plain @click="router.push({ path: '/teaching', query: { course_id: id } })">{{ teachLabel }}</el-button>
              <el-button v-else-if="auth.isLoggedIn && course && !course.is_free" size="large" type="success" plain disabled>本课作业与考试（购买后开放）</el-button>
              <el-button v-if="hasTeachAccess" size="large" type="warning" plain @click="router.push({ path: '/teaching', query: { course_id: id, tab: 'assess' } })">课程知识评估<template v-if="assessScore !== null">（已评估 {{ assessScore }} 分）</template></el-button>
              <el-button v-else-if="auth.isLoggedIn && course && !course.is_free" size="large" type="warning" plain disabled>课程知识评估（购买后开放）</el-button>
            </div>
          </el-col>
          <el-col :xs="24" :sm="9">
            <div class="cover-panel">
              <img v-if="coverFor(course)" :src="coverFor(course)" :alt="course.title" />
              <div v-else class="cover-fallback">{{ (course.title || '课').slice(0, 2) }}</div>
              <div class="cover-overlay">
                <span class="cp-title">{{ course.title }}</span>
                <span class="cp-sub">已完成 {{ doneCount }} / {{ chapters.length }} 章学习</span>
              </div>
            </div>
            <el-card shadow="never" class="teacher-card" v-if="teacher">
              <h4>讲师</h4>
              <p class="t-name">{{ teacher.name }} <el-tag size="small">{{ teacher.title || '' }}</el-tag></p>
              <p class="meta">{{ teacher.org || '' }}</p>
              <p class="intro">{{ teacher.bio || '' }}</p>
            </el-card>
          </el-col>
        </el-row>
      </el-card>

      <!-- 教师工具区：本课讲师/admin 可见，广播通知发给本课全体在学学生 -->
      <el-card v-if="canBroadcast" class="block">
        <h3>教师工具</h3>
        <p class="meta">向本课全体在学学生发送站内通知，学生点击通知即可回到本课。</p>
        <el-button type="primary" plain @click="openBroadcast">广播通知</el-button>
      </el-card>

      <el-card v-if="course.kind === 'practice' && (learnRecord || hasTeachAccess)" class="block practice-entry">
        <h3>实训流程</h3>
        <p class="meta">本课是实训课：选项目 → 设计方案 → 电路与程序 → 提交作品，四阶段推进，进度按阶段计算。</p>
        <el-button type="primary" @click="router.push('/practice/' + id)">进入实训流程</el-button>
      </el-card>

      <el-card v-if="chapters.length && learnRecord" class="block">
        <h3>学习进度</h3>
        <div class="progress-flex">
          <div class="topo">
            <div v-if="graphLayout" class="topo-scroll">
            <svg :viewBox="`0 0 ${graphLayout.W} ${graphLayout.H}`" class="topo-svg topo-svg-fixed" :style="{ width: graphLayout.W + 'px' }" role="img" aria-label="课程知识拓扑图">
              <defs>
                <marker id="topoArrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto-start-reverse">
                  <path d="M 0 0 L 10 5 L 0 10 z" fill="#94a3b8" />
                </marker>
              </defs>
              <line v-for="(e, i) in graphLayout.edges" :key="'ge' + i" :x1="e.x1" :y1="e.y1" :x2="e.x2" :y2="e.y2" :stroke="e.done ? '#22c55e' : '#cbd5e1'" stroke-width="2" marker-end="url(#topoArrow)" />
              <g v-for="p in graphLayout.list" :key="p.id">
                <text :x="p.x" :y="p.y - 33" text-anchor="middle" font-size="11" fill="#9ca3af">第{{ p.chapter_sort }}章</text>
                <rect :x="p.x - 79" :y="p.y - 24" width="158" height="48" rx="12" :fill="p.color" />
                <text :x="p.x" :y="p.y - 1" text-anchor="middle" fill="#fff" font-size="12.5" font-weight="600">{{ p.line1 }}</text>
                <text v-if="p.line2" :x="p.x" :y="p.y + 16" text-anchor="middle" fill="#fff" font-size="12.5" font-weight="600">{{ p.line2 }}</text>
              </g>
            </svg>
            </div>
            <svg v-else :viewBox="`0 0 ${topoWidth} 128`" class="topo-svg" role="img" aria-label="学习进度拓扑图">
              <line v-for="(e, i) in topoEdges" :key="'e' + i" :x1="e.x1" y1="44" :x2="e.x2" y2="44" :stroke="e.done ? '#22c55e' : '#d1d5db'" stroke-width="4" stroke-linecap="round" />
              <g v-for="n in topoNodes" :key="n.id">
                <circle :cx="n.x" cy="44" r="24" :fill="n.color" stroke="#fff" stroke-width="3" />
                <text :x="n.x" y="50" text-anchor="middle" fill="#fff" font-size="15" font-weight="700">{{ n.mark }}</text>
                <text :x="n.x" y="94" text-anchor="middle" font-size="12.5" fill="#374151">{{ n.line1 }}</text>
                <text :x="n.x" y="112" text-anchor="middle" font-size="12" fill="#6b7280">{{ n.line2 }}</text>
              </g>
            </svg>
            <p class="meta">{{ progressSummary }}</p>
            <p v-if="graphLayout" class="meta">知识拓扑与课程目录同步：一个章节一个节点，颜色对应章节学习状态，箭头表示先后顺序——先学箭头尾、再学箭头头。</p>
          </div>
          <div class="reco">
            <h4>学习进度推荐</h4>
            <ul>
              <li v-for="(r, i) in recoList" :key="i">{{ r }}</li>
            </ul>
            <p v-if="relatedCourse" class="reco-link">同体系进阶推荐：<router-link :to="`/courses/${relatedCourse.id}`">《{{ relatedCourse.title }}》</router-link></p>
            <el-button size="small" type="primary" plain @click="askCompanion">让小艾按我的进度给建议</el-button>
          </div>
        </div>
      </el-card>

      <el-card class="block">
        <h3>课程目录</h3>
        <p class="meta" style="margin:4px 0 8px">点章节行左侧的展开箭头，可在本页内观看本章视频、阅读本章文档，不用跳出当前页面。</p>
        <el-empty v-if="chapters.length === 0" description="暂无目录" />
        <el-table v-else :data="chapters" :show-header="false" style="width:100%" :row-class-name="chapterRowClass">
          <el-table-column type="expand">
            <template #default="{ row }">
              <div class="ch-media">
                <div v-if="contentLocked" class="ch-locked">本课为付费课程：付费成功后即可观看本章视频、阅读本章文档。</div>
                <template v-else>
                  <video v-if="row.video_url" :src="row.video_url" controls preload="metadata" class="ch-video"></video>
                  <div v-else class="ch-video-empty">课程视频位 · 讲师尚未上传本章视频</div>
                  <div v-if="row.doc_url" class="ch-doc">
                    <p class="ch-doc-title">本章文档（在本页内阅读）</p>
                    <iframe :src="row.doc_url" class="ch-doc-frame" title="本章文档"></iframe>
                  </div>
                </template>
              </div>
            </template>
          </el-table-column>
          <el-table-column prop="sort" label="序" width="50" />
          <el-table-column prop="title" label="章节" />
          <el-table-column v-if="!isNarrow" prop="duration_minutes" label="时长" width="110">
            <template #default="{ row }">{{ row.duration_minutes }} 分钟</template>
          </el-table-column>
          <el-table-column label="学习状态" :width="isNarrow ? 158 : 250">
            <template #default="{ row }">
              <el-tag v-if="learnRecord && row.id === learnRecord.last_chapter_id" type="warning" size="small">学到这里</el-tag>
              <el-tag v-if="completedIds.includes(row.id)" type="success" size="small" style="margin-left:4px">已完成</el-tag>
              <el-button v-else-if="learnRecord" size="small" type="primary" link @click="completeChapter(row)">学完本章</el-button>
              <el-button v-if="hasTeachAccess && chapterExamMap[row.sort]" size="small" type="success" link @click="router.push('/teaching/exam/' + chapterExamMap[row.sort])">章节测试</el-button>
            </template>
          </el-table-column>
        </el-table>
        <p v-if="learnRecord" class="meta" style="margin-top:8px">进度按已学完的章节数自动计算（当前 {{ Math.round(learnRecord.progress) }}%），学完一章点一次「学完本章」即可。</p>
      </el-card>

      <el-card class="block">
        <h3>学员评论</h3>
        <div v-if="auth.isLoggedIn && learnRecord" class="comment-form">
          <el-rate v-model="commentForm.rating" />
          <el-input v-model="commentForm.content" type="textarea" :rows="2" placeholder="说说你的学习感受…" />
          <el-button type="primary" @click="submitComment">{{ myComment ? '更新我的评论' : '发表评论' }}</el-button>
          <span v-if="myComment" class="meta">你已评论过本课程，再次提交将更新你的评论（一人一评）。</span>
        </div>
        <el-alert v-else-if="auth.isLoggedIn" type="info" :closable="false" title="开始学习本课程后可发表评论" />
        <el-alert v-else type="info" :closable="false" title="登录后可发表评论" />
        <el-empty v-if="comments.length === 0" description="暂无评论" />
        <div v-for="cm in comments" :key="cm.id" class="comment">
          <div class="c-head">
            <b>{{ cm.nickname || ('用户' + cm.user_id) }}</b>
            <el-rate :model-value="cm.rating" disabled size="small" />
            <span class="meta">{{ fmtTime(cm.created_at) }}</span>
          </div>
          <p>{{ cm.content }}</p>
        </div>
      </el-card>

      <el-card class="block">
        <h3>学习社区</h3>
        <p class="intro">在本课程的社区帖子里提问、分享学习心得，和同学一起讨论。</p>
        <div class="actions">
          <el-button type="primary" @click="router.push({ path: '/community', query: { course_id: id } })">查看本课程社区帖子</el-button>
          <el-button @click="router.push({ path: '/community', query: { course_id: id } })">去社区发帖提问</el-button>
        </div>
      </el-card>
    </template>

    <!-- 课程广播弹窗：写标题/正文发送给本课全体学生，下方是本课广播记录 -->
    <el-dialog v-model="broadcastVisible" title="广播通知" width="min(560px, 94vw)">
      <el-form label-width="52px">
        <el-form-item label="标题"><el-input v-model="broadcastForm.title" maxlength="150" placeholder="如：本周提醒" /></el-form-item>
        <el-form-item label="内容"><el-input v-model="broadcastForm.content" type="textarea" :rows="4" maxlength="5000" placeholder="要通知学生的事项" /></el-form-item>
      </el-form>
      <div class="bc-history">
        <h4 class="bc-h">本课广播记录</h4>
        <el-empty v-if="broadcasts.length === 0" description="还没有发过广播" :image-size="48" />
        <div v-for="b in broadcasts" :key="b.id" class="bc-item">
          <div class="bc-line">
            <b>{{ b.title }}</b>
            <span class="meta">{{ fmtTime(b.created_at) }} · 接收 {{ b.recipient_count }} 人 · 已读 {{ b.read_count }} 人</span>
          </div>
          <p class="bc-content">{{ b.content }}</p>
        </div>
      </div>
      <template #footer>
        <el-button @click="broadcastVisible = false">关闭</el-button>
        <el-button type="primary" :loading="broadcastSending" @click="sendBroadcast">发送给全体学生</el-button>
      </template>
    </el-dialog>

    <!-- 模拟支付弹窗 -->
    <el-dialog v-model="payVisible" title="模拟支付" width="min(420px, 92vw)">
      <p>课程：{{ course?.title }}</p>
      <p>订单号：{{ pendingOrder?.order_no }}</p>
      <p>应付金额：<b class="price">¥{{ pendingOrder?.amount }}</b></p>
      <p class="meta">演示环境为模拟支付，不会产生真实扣款。</p>
      <template #footer>
        <el-button @click="payVisible = false">稍后支付（去我的订单）</el-button>
        <el-button type="primary" :loading="paying" @click="pay">确认支付</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowLeft } from '@element-plus/icons-vue'
import { aiApi, courseApi, redeemApi, teachingApi } from '../api'
import { useAuthStore } from '../store/auth'
import { coverFor } from '../utils/covers'
import { askCompanion as askGlobalCompanion } from '../utils/companionBus'

// 当前路由、路由跳转与登录状态仓库
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
// 路由参数中的课程 ID（字符串转数字）
const id = Number(route.params.id)

// 详情加载状态
const loading = ref(false)
// 课程详情、讲师信息、章节目录与评论列表
const course = ref(null)
const teacher = ref(null)
const chapters = ref([])
const comments = ref([])
// 当前用户是否已收藏本课程、已有的学习记录（有则表示已开始学习）
const isFavorite = ref(false)
const learnRecord = ref(null)
// 已学完的章节 ID 列表（后端按完成记录返回，审计#6）
const completedIds = ref([])
// 付费未购锁定（后端判定）：锁定时章节视频/文档地址不下发，展开区只显示购买提示
const contentLocked = ref(false)
// 发表评论表单：评分与内容
const commentForm = reactive({ rating: 5, content: '' })
// 当前用户在本课已有的评论（一人一评，有则再次提交为更新）
const myComment = computed(() => comments.value.find((cm) => auth.user && cm.user_id === auth.user.id) || null)

// 作业及考试跳转权限：学生须已参加本课（有学习记录），讲师须是本课讲师，管理员不限；
// 付费未购的学生点不进去（按钮呈锁定态），与后端「参加范围才收录」的口径一致
const hasTeachAccess = computed(() => {
  if (!auth.isLoggedIn) return false
  if (auth.user?.role === 'admin') return true
  if (teacher.value && auth.user && teacher.value.user_id === auth.user.id) return true
  return !!learnRecord.value
})

// 广播权限：仅本课讲师本人或 admin（比 hasTeachAccess 更严，学生有学习记录也不行）
const canBroadcast = computed(() => {
  if (!auth.isLoggedIn) return false
  if (auth.user?.role === 'admin') return true
  return !!(teacher.value && auth.user && teacher.value.user_id === auth.user.id)
})

// ---- 课程广播 ----
const broadcastVisible = ref(false)
const broadcastSending = ref(false)
const broadcastForm = reactive({ title: '', content: '' })
const broadcasts = ref([])

async function loadBroadcasts() {
  try {
    const res = await courseApi.broadcasts(id)
    broadcasts.value = res.items || []
  } catch (e) { /* 拉不到记录不阻塞发送表单 */ }
}

function openBroadcast() {
  broadcastVisible.value = true
  loadBroadcasts()
}

async function sendBroadcast() {
  if (!broadcastForm.title.trim() || !broadcastForm.content.trim()) {
    ElMessage.warning('标题和内容都要填写')
    return
  }
  broadcastSending.value = true
  try {
    const res = await courseApi.broadcast(id, {
      title: broadcastForm.title.trim(), content: broadcastForm.content.trim()
    })
    ElMessage.success(`已发送，${res.recipient_count} 名学生收到通知`)
    broadcastForm.title = ''
    broadcastForm.content = ''
    await loadBroadcasts()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '发送失败，请稍后重试')
  } finally { broadcastSending.value = false }
}

// 本课作业与考试数量（跳转通道按钮文案；拉不到时只显示入口名）
const teachCounts = ref(null)
const teachExams = ref([])
const assessScore = ref(null)
// 窄屏（手机）时章节表隐藏时长列、收窄状态列，避免最右列被挤出屏幕
const isNarrow = ref(typeof window !== 'undefined' && window.innerWidth < 700)
if (typeof window !== 'undefined') {
  window.addEventListener('resize', () => { isNarrow.value = window.innerWidth < 700 })
}
// 章节测试映射：考试标题「第N章章节测试：…」→ 章节序号对应的考试 id（章节行按钮直达用）
const chapterExamMap = computed(() => {
  const map = {}
  for (const e of teachExams.value) {
    const m = /第(\d+)章章节测试/.exec(e.title || '')
    if (m) map[Number(m[1])] = e.id
  }
  return map
})
const teachLabel = computed(() => teachCounts.value ? `本课作业与考试（作业 ${teachCounts.value.a} · 考试 ${teachCounts.value.e}）` : '本课作业与考试')
async function loadTeachCounts() {
  if (!auth.isLoggedIn) return
  try {
    // 按 course_id 向后端精确取数（未参加的学生后端返回 404，计数保持为空、按钮只显示入口名）
    const [as, es] = await Promise.all([
      teachingApi.listAssignments({ course_id: id }),
      teachingApi.listExams({ course_id: id }),
    ])
    teachExams.value = es.items || []
    if (auth.user?.role === 'student') {
      try {
        const assess = await teachingApi.getAssessment(id)
        if (assess && typeof assess.mastery_score === 'number') assessScore.value = assess.mastery_score
      } catch { /* 尚未生成评估，按钮不带分数 */ }
    }
    teachCounts.value = {
      a: (as.items || []).length,
      e: teachExams.value.length,
    }
  } catch { /* 入口照常显示 */ }
}

// 同体系进阶推荐课程（小艾已全局挂载于布局层，本页不再持有其引用）
const relatedCourse = ref(null)

// ---- 学习进度拓扑图与进度推荐 ----
// 章节按 sort 排序后的目录（拓扑图与推荐共用同一份顺序）
const sortedChapters = computed(() => [...chapters.value].sort((a, b) => a.sort - b.sort))
// 已完成章数、全课总时长与剩余时长（分钟）
const doneCount = computed(() => sortedChapters.value.filter((c) => completedIds.value.includes(c.id)).length)
const totalMinutes = computed(() => sortedChapters.value.reduce((s, c) => s + (c.duration_minutes || 0), 0))
const remainMinutes = computed(() => sortedChapters.value.filter((c) => !completedIds.value.includes(c.id)).reduce((s, c) => s + (c.duration_minutes || 0), 0))
// 下一章 = 第一个未完成的章节（推荐的学习承接点）
const nextChapter = computed(() => sortedChapters.value.find((c) => !completedIds.value.includes(c.id)) || null)

// 章节在拓扑图中的状态：done 已完成 / current 学到这里 / next 推荐下一章 / todo 未开始
function chapterState(ch) {
  if (completedIds.value.includes(ch.id)) return 'done'
  if (learnRecord.value && learnRecord.value.last_chapter_id === ch.id) return 'current'
  if (nextChapter.value && ch.id === nextChapter.value.id) return 'next'
  return 'todo'
}
const STATE_STYLE = {
  done: { color: '#22c55e', mark: '✓' },
  current: { color: '#f59e0b', mark: '▶' },
  next: { color: '#3b82f6', mark: '»' },
  todo: { color: '#c0c4cc', mark: '' }
}
// 把章节标题拆成「第X章」与余下部分两行，余下过长时截断
function splitChapterTitle(title) {
  const idx = (title || '').indexOf(' ')
  const head = idx > 0 ? title.slice(0, idx) : (title || '')
  let rest = idx > 0 ? title.slice(idx + 1) : ''
  if (rest.length > 11) rest = rest.slice(0, 11) + '…'
  return [head, rest]
}
// 拓扑图画布宽度随章节数扩展，节点等距横排成链
const topoWidth = computed(() => Math.max(560, sortedChapters.value.length * 190))
const topoNodes = computed(() => sortedChapters.value.map((ch, i) => {
  const st = STATE_STYLE[chapterState(ch)]
  const [line1, line2] = splitChapterTitle(ch.title)
  return {
    id: ch.id,
    x: (i + 0.5) * (topoWidth.value / Math.max(1, sortedChapters.value.length)),
    color: st.color, mark: st.mark || String(ch.sort), line1, line2
  }
}))
// 相邻节点之间的连线：前一章已完成则连线变绿，表示进度已推进到此
const topoEdges = computed(() => topoNodes.value.slice(1).map((n, i) => ({
  x1: topoNodes.value[i].x + 26, x2: n.x - 26,
  done: completedIds.value.includes(sortedChapters.value[i].id)
})))
// ---- 课程知识拓扑（后端按课程内容生成：章节 + 讲义要点 → 知识点与前置边） ----
// 登录后拉取；未登录或拉取失败时 topoGraph 为空，页面回退到上方章节链图
const topoGraph = ref(null)
const topoSource = ref('')
// 知识点标签拆两行（每行约 9 字），与后端 18 字上限对应
function wrapPointLabel(label) {
  const t = label || ''
  return t.length <= 9 ? [t, ''] : [t.slice(0, 9), t.slice(9, 18)]
}
// 分层布局：depth = 从任一起点到该节点的最长前置路径；同层节点纵向均分，
// 节点颜色沿用章节学习状态（done/current/next/todo），边在源章节学完时变绿
const graphLayout = computed(() => {
  const g = topoGraph.value
  if (!g || !g.nodes?.length) return null
  const depth = {}
  g.nodes.forEach((n) => { depth[n.id] = 0 })
  for (let k = 0; k < g.nodes.length; k++) {
    (g.edges || []).forEach((e) => {
      if (depth[e.from] !== undefined && depth[e.to] !== undefined && depth[e.to] < depth[e.from] + 1) {
        depth[e.to] = depth[e.from] + 1
      }
    })
  }
  const cols = {}
  g.nodes.forEach((n) => { (cols[depth[n.id]] = cols[depth[n.id]] || []).push(n) })
  const keys = Object.keys(cols).map(Number).sort((a, b) => a - b)
  const maxRows = Math.max(...keys.map((k) => cols[k].length))
  const H = Math.max(210, maxRows * 98)
  const W = keys.length * 204 + 20
  const pos = {}
  const list = []
  const chOf = {}
  keys.forEach((k, ci) => {
    cols[k].forEach((n, ri) => {
      chOf[n.id] = n.chapter_id
      const ch = sortedChapters.value.find((c) => c.id === n.chapter_id)
      const st = ch ? STATE_STYLE[chapterState(ch)] : STATE_STYLE.todo
      const [line1, line2] = wrapPointLabel(n.label)
      const p = { id: n.id, x: 102 + ci * 204, y: (ri + 0.5) * (H / cols[k].length), color: st.color, line1, line2, chapter_sort: n.chapter_sort }
      pos[n.id] = p
      list.push(p)
    })
  })
  const edges = (g.edges || []).filter((e) => pos[e.from] && pos[e.to]).map((e) => ({
    x1: pos[e.from].x + 79, y1: pos[e.from].y, x2: pos[e.to].x - 83, y2: pos[e.to].y,
    done: completedIds.value.includes(chOf[e.from])
  }))
  return { W, H, list, edges }
})

const progressSummary = computed(() => {
  if (!sortedChapters.value.length) return ''
  if (!learnRecord.value) return `共 ${sortedChapters.value.length} 章 · 总时长约 ${totalMinutes.value} 分钟 · 尚未开始学习`
  return `已完成 ${doneCount.value}/${sortedChapters.value.length} 章 · 进度 ${Math.round(learnRecord.value.progress || 0)}% · 剩余约 ${remainMinutes.value} 分钟`
})

// 学习进度推荐：按当前进度与课程内容（章节构成/时长/同体系课程）生成
const recoList = computed(() => {
  const chs = sortedChapters.value
  if (!chs.length) return []
  if (!learnRecord.value) {
    return [
      `还没开始学习：先点上方「开始学习」，从「${chs[0].title}」进入，约 ${chs[0].duration_minutes} 分钟，先把本课的概念地图建立起来。`,
      `全课共 ${chs.length} 章、约 ${totalMinutes.value} 分钟，内容按「概述 → 核心知识 → 综合练习」递进，建议按目录顺序学，不要跳章。`
    ]
  }
  const next = nextChapter.value
  if (next) {
    const list = [`下一章推荐：「${next.title}」（约 ${next.duration_minutes} 分钟），它是你当前进度的自然承接点。`]
    if (next.title.includes('综合练习')) {
      list.push('下一章是综合练习：先打开课程讲义回看上一章的「本章小结」自查一遍，再动手做练习，效果更好。')
    } else if (next.title.includes('核心知识')) {
      list.push('下一章是核心知识章，信息密度最高：建议分两轮学，第一轮通读理脉络，第二轮跟着讲义示例动手练。')
    }
    if (remainMinutes.value > 0) {
      list.push(`本课还剩约 ${remainMinutes.value} 分钟内容，按每天 30 分钟，约 ${Math.ceil(remainMinutes.value / 30)} 天可以学完。`)
    }
    return list
  }
  return [
    '本课已全部学完：建议打开课程讲义从头快速复盘一遍，再去「学习报告」看看自己的学习画像。',
    '想检验掌握程度，可以到「数字人 AI 面试」做一轮本方向的模拟自测。'
  ]
})

// 点「让小艾给建议」：经事件总线请全局小艾打开面板并按当前进度问一句
function askCompanion() {
  const p = learnRecord.value ? Math.round(learnRecord.value.progress || 0) : 0
  const next = nextChapter.value
  askGlobalCompanion(next
    ? `我正在学《${course.value?.title}》，进度 ${p}%，下一章是「${next.title}」，给我一个具体的学习建议`
    : `我已经学完《${course.value?.title}》，帮我规划一下复习和下一步学习`)
}

// 模拟支付弹窗显隐、支付提交状态与待支付订单
const payVisible = ref(false)
const paying = ref(false)
const pendingOrder = ref(null)

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 加载课程详情，并拆分回填课程、讲师、章节、评论、收藏与学习记录
async function load() {
  loading.value = true
  try {
    const res = await courseApi.detail(id)
    course.value = res.course
    teacher.value = res.teacher
    chapters.value = res.chapters || []
    comments.value = res.comments || []
    isFavorite.value = !!res.is_favorite
    learnRecord.value = res.learn_record
    completedIds.value = res.completed_chapter_ids || []
    contentLocked.value = !!res.content_locked
    // 知识拓扑：登录后由后端按本课内容（章节+讲义要点）生成；失败则保持章节链回退
    if (auth.isLoggedIn) {
      try {
        const topo = await aiApi.topology(id)
        if (topo?.nodes?.length) {
          topoGraph.value = topo
          topoSource.value = topo.source || ''
        }
      } catch { /* 拓扑拉取失败不影响详情页其余内容 */ }
    }
    // 同体系进阶推荐：拉同技术体系课程，挑一门不是本课的放进推荐区
    if (res.course?.tech_system) {
      try {
        const list = await courseApi.list({ tech_system: res.course.tech_system, size: 8 })
        relatedCourse.value = (list.items || []).find((c) => c.id !== id) || null
      } catch { relatedCourse.value = null }
    }
  } finally { loading.value = false }
  // 续学定位（审计#7）：把上次学到的章节滚动到可见位置
  await nextTick()
  document.querySelector('.last-chapter-row')?.scrollIntoView({ block: 'center', behavior: 'smooth' })
}

// 章节行样式：上次学到的章节高亮（配合上方的滚动定位实现断点续学）
function chapterRowClass({ row }) {
  return learnRecord.value && row.id === learnRecord.value.last_chapter_id ? 'last-chapter-row' : ''
}

// 学完本章：调完成后端按完成占比重算进度，本地同步学习记录与完成标记
async function completeChapter(row) {
  const rec = await courseApi.completeChapter(id, row.id)
  learnRecord.value = rec
  if (!completedIds.value.includes(row.id)) completedIds.value.push(row.id)
  ElMessage.success(`已学完本章，当前进度 ${Math.round(rec.progress)}%`)
}

// 登录校验：未登录时提示并跳登录页（带回跳地址），返回是否已登录，供收藏/学习等操作前调用
function requireLogin() {
  if (!auth.isLoggedIn) {
    ElMessage.warning('请先登录')
    router.push({ path: '/login', query: { redirect: route.fullPath } })
    return false
  }
  return true
}

// 切换收藏状态，并以后端返回结果为准更新本地收藏标记
async function toggleFav() {
  if (!requireLogin()) return
  const res = await courseApi.toggleFavorite(id)
  isFavorite.value = res.is_favorite
  ElMessage.success(res.msg)
}

// 开始学习：免费或已购课程直接生成学习记录；付费未购课程返回订单，转入模拟支付弹窗
// 兑换码报名：成功后重新拉详情（学习记录与解锁状态随之刷新）
const redeemCode = ref('')
const redeemBusy = ref(false)
async function doRedeem() {
  if (!auth.isLoggedIn) return router.push({ path: '/login', query: { redirect: route.fullPath } })
  if (!redeemCode.value.trim()) return ElMessage.warning('请输入兑换码')
  redeemBusy.value = true
  try {
    const res = await redeemApi.redeem(redeemCode.value.trim())
    ElMessage.success(res.msg || '兑换成功')
    await load()
    await loadTeachCounts()
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '兑换失败')
  } finally { redeemBusy.value = false }
}

async function startLearning() {
  if (!requireLogin()) return
  const res = await courseApi.start(id)
  if (res.type === 'learning') {
    learnRecord.value = res.learn_record
    ElMessage.success('已开始学习，去「我的学习」查看进度')
    await loadTeachCounts()
  } else if (res.type === 'order') {
    pendingOrder.value = res.order
    payVisible.value = true
  }
}

// 确认模拟支付：支付待支付订单，成功后关弹窗并重新加载详情以刷新学习状态
async function pay() {
  paying.value = true
  try {
    const res = await courseApi.payOrder(pendingOrder.value.id)
    ElMessage.success(res.msg || '支付成功')
    payVisible.value = false
    await load()
    await loadTeachCounts()
  } finally { paying.value = false }
}

// 发表评论：校验内容非空后提交，重置表单并重新加载以显示新评论
async function submitComment() {
  if (!commentForm.content.trim()) return ElMessage.warning('评论内容不能为空')
  await courseApi.comment(id, { ...commentForm })
  ElMessage.success('评论已发表')
  commentForm.content = ''
  commentForm.rating = 5
  await load()
}

// 页面挂载时加载课程详情
onMounted(() => { load(); loadTeachCounts() })
</script>

<style scoped>
.head { margin-top: 8px; }
.cover-panel { position: relative; border-radius: 18px; overflow: hidden; height: 196px; background: linear-gradient(120deg, #0071e3, #0090ff 55%, #64d2ff); }
.cover-panel img { width: 100%; height: 100%; object-fit: cover; display: block; }
.cover-fallback { height: 100%; display: flex; align-items: center; justify-content: center; color: #fff; font-size: 40px; font-weight: 700; letter-spacing: 4px; }
.cover-overlay { position: absolute; left: 0; right: 0; bottom: 0; padding: 26px 16px 13px; display: flex; flex-direction: column; gap: 2px; color: #fff; background: linear-gradient(transparent, rgba(0, 0, 0, 0.52)); }
.cp-title { font-size: 16.5px; font-weight: 700; letter-spacing: -0.01em; }
.cp-sub { font-size: 12.5px; opacity: 0.88; }
.status-row { margin: 4px 0 14px; }
.status-pill { display: inline-flex; align-items: center; border-radius: 999px; padding: 5px 13px; font-size: 13px; font-weight: 600; }
.status-pill.ok { background: rgba(22, 163, 74, 0.1); color: #16a34a; }
.status-pill.lock { background: #f5f5f7; color: #6e6e73; }
.title { margin: 0 0 10px; }
.tags { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
.meta { color: #909399; font-size: 13px; }
.intro { color: #606266; line-height: 1.7; white-space: pre-wrap; }
.actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 12px; }
.teacher-card { margin-top: 14px; }
.teacher-card h4 { margin-top: 0; }
.t-name { font-size: 16px; }
.block { margin-top: 14px; }
.block h3 { margin-top: 0; }
.comment-form { display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px; align-items: flex-start; }
.comment { border-top: 1px solid #ebeef5; padding: 10px 0; }
.c-head { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.price { color: #f56c6c; font-size: 18px; }
:deep(.last-chapter-row) { background: var(--app-last-chapter-bg); }
.progress-flex { display: flex; gap: 28px; flex-wrap: wrap; }
.topo { flex: 1 1 500px; min-width: 290px; }
.topo-svg { width: 100%; height: auto; display: block; }
/* 知识拓扑按原始尺寸渲染、容器内横向滚动，避免节点多时被整体压缩到看不清 */
.topo-scroll { overflow-x: auto; overflow-y: hidden; padding-bottom: 6px; }
.topo-svg-fixed { max-width: none; }
.reco { flex: 1 1 250px; min-width: 240px; }
.reco h4 { margin: 2px 0 8px; font-size: 15px; color: #1e3a8a; }
.reco ul { margin: 0; padding-left: 18px; }
.reco li { line-height: 1.85; font-size: 13.5px; color: #374151; }
.reco-link { font-size: 13.5px; margin: 10px 0; }
.reco-link a { color: #409eff; text-decoration: none; }
.reco-link a:hover { text-decoration: underline; }
.ch-media { padding: 10px 16px 14px 58px; }
.ch-video { width: 100%; max-width: 640px; max-height: 360px; border-radius: 8px; background: #000; display: block; }
.ch-video-empty { max-width: 640px; padding: 34px 0; text-align: center; color: #909399; background: #f5f7fa; border: 1px dashed #c0c4cc; border-radius: 8px; font-size: 14px; }
.ch-locked { max-width: 640px; padding: 26px 16px; text-align: center; color: #b45309; background: #fffbeb; border: 1px dashed #f59e0b; border-radius: 8px; font-size: 14px; }
.ch-doc { margin-top: 12px; }
.ch-doc-title { font-size: 13px; color: #6b7280; margin: 0 0 6px; }
.ch-doc-frame { width: 100%; max-width: 880px; height: 520px; border: 1px solid #e5e7eb; border-radius: 8px; background: #fff; display: block; }
.bc-history { margin-top: 8px; }
.bc-h { margin: 10px 0 6px; }
.bc-item { border-top: 1px solid var(--el-border-color-lighter); padding: 8px 0; }
.bc-line { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.bc-content { margin: 4px 0 0; color: var(--el-text-color-regular); font-size: 13px; white-space: pre-wrap; word-break: break-word; }
</style>
