<!-- 页面用途：后台管理页，按页签管理课程、讲师、职位、职位申请审核、订单与用户，讲师/普通管理与管理员可见范围按角色区分 -->
<template>
  <div class="page">
    <el-card>
      <el-tabs v-model="tab">
        <!-- 课程管理：admin / teacher -->
        <el-tab-pane label="课程管理" name="courses">
          <el-button type="primary" class="mb" @click="openCourse()">新建课程</el-button>
          <el-table :data="visibleCourses" stripe style="width:100%">
            <el-table-column prop="title" label="课程" min-width="180" />
            <el-table-column prop="category" label="类别" width="80" />
            <el-table-column prop="teacher_name" label="讲师" width="100" />
            <el-table-column label="费用" width="90">
              <template #default="{ row }">{{ row.enroll_mode === 'redeem' ? '兑换码' : row.is_free ? '免费' : '¥' + row.price }}</template>
            </el-table-column>
            <el-table-column prop="learner_count" label="在学" width="70" />
            <el-table-column label="状态" width="80">
              <template #default="{ row }"><el-tag :type="row.status === 1 ? 'success' : 'info'">{{ row.status === 1 ? '上架' : '下架' }}</el-tag></template>
            </el-table-column>
            <el-table-column label="操作" width="360">
              <template #default="{ row }">
                <el-button size="small" @click="openCourse(row)">编辑</el-button>
                <el-button size="small" @click="openLearners(row)">学员</el-button>
                <el-button v-if="row.enroll_mode === 'redeem'" size="small" type="primary" plain @click="openRedeem(row)">兑换码</el-button>
                <el-button size="small" :type="row.status === 1 ? 'warning' : 'success'" @click="shelfCourse(row)">
                  {{ row.status === 1 ? '下架' : '上架' }}
                </el-button>
                <el-button v-if="auth.isAdmin" size="small" type="danger" @click="removeCourse(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- 讲师管理 -->
        <el-tab-pane label="讲师管理" name="teachers">
          <el-button v-if="auth.isAdmin" type="primary" class="mb" @click="openTeacher()">新建讲师</el-button>
          <el-table :data="teachers" stripe style="width:100%">
            <el-table-column prop="name" label="姓名" width="120" />
            <el-table-column prop="title" label="职称" width="140" />
            <el-table-column prop="org" label="机构" min-width="140" />
            <el-table-column prop="bio" label="简介" min-width="200" show-overflow-tooltip />
            <el-table-column v-if="auth.isAdmin" label="操作" width="150">
              <template #default="{ row }">
                <el-button size="small" @click="openTeacher(row)">编辑</el-button>
                <el-button size="small" type="danger" @click="removeTeacher(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- 职位管理：admin / teacher -->
        <el-tab-pane label="职位管理" name="jobs">
          <el-button type="primary" class="mb" @click="openJob()">新建职位</el-button>
          <el-table :data="jobs" stripe style="width:100%">
            <el-table-column prop="title" label="职位" min-width="160" />
            <el-table-column prop="company_name" label="公司" min-width="140" />
            <el-table-column prop="category" label="分类" width="110" />
            <el-table-column prop="city" label="城市" width="80" />
            <el-table-column label="状态" width="80">
              <template #default="{ row }"><el-tag :type="row.status === 1 ? 'success' : 'info'">{{ row.status === 1 ? '上架' : '下架' }}</el-tag></template>
            </el-table-column>
            <el-table-column label="操作" width="240">
              <template #default="{ row }">
                <el-button size="small" @click="openJob(row)">编辑</el-button>
                <el-button size="small" :type="row.status === 1 ? 'warning' : 'success'" @click="shelfJob(row)">
                  {{ row.status === 1 ? '下架' : '上架' }}
                </el-button>
                <el-button v-if="auth.isAdmin" size="small" type="danger" @click="removeJob(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <!-- 申请审核：admin 全部 / teacher 仅本人发布的职位（后端做范围过滤） -->
        <el-tab-pane v-if="auth.canManage" label="申请审核" name="applications">
          <el-table :data="applications" stripe style="width:100%">
            <el-table-column prop="job_title" label="职位" min-width="150" />
            <el-table-column prop="company_name" label="公司" min-width="130" />
            <el-table-column prop="user_id" label="申请人ID" width="90" />
            <el-table-column label="状态" width="90">
              <template #default="{ row }"><el-tag :type="row.status === '通过' ? 'success' : row.status === '拒绝' ? 'danger' : 'warning'">{{ row.status }}</el-tag></template>
            </el-table-column>
            <el-table-column label="简历" min-width="180" show-overflow-tooltip>
              <template #default="{ row }">{{ row.resume_text || row.resume_url || '-' }}</template>
            </el-table-column>
            <el-table-column label="操作" width="110">
              <template #default="{ row }"><el-button size="small" type="primary" @click="openReview(row)">审核</el-button></template>
            </el-table-column>
          </el-table>
          <el-pagination v-model:current-page="appsPage" :total="appsTotal" :page-size="PAGE_SIZE"
            layout="prev, pager, next, total" class="pager" @current-change="loadApplications" />
        </el-tab-pane>

        <!-- 订单管理：admin -->
        <el-tab-pane v-if="auth.isAdmin" label="订单管理" name="orders">
          <el-select v-model="orderStatus" placeholder="全部状态" clearable class="mb" style="width:160px" @change="() => { ordersPage = 1; loadOrders() }">
            <el-option v-for="s in ['待支付', '已支付', '已取消', '已退款']" :key="s" :label="s" :value="s" />
          </el-select>
          <el-table :data="orders" stripe style="width:100%">
            <el-table-column prop="order_no" label="订单号" min-width="170" />
            <el-table-column prop="course_title" label="课程" min-width="150" />
            <el-table-column prop="user_id" label="用户ID" width="80" />
            <el-table-column label="金额" width="90"><template #default="{ row }">¥{{ row.amount }}</template></el-table-column>
            <el-table-column label="状态" width="170">
              <template #default="{ row }">
                <el-select :model-value="row.status" size="small" style="width:110px" @change="(v) => changeOrderStatus(row, v)">
                  <el-option v-for="s in orderOptions(row)" :key="s" :label="s" :value="s" />
                </el-select>
              </template>
            </el-table-column>
          </el-table>
          <el-pagination v-model:current-page="ordersPage" :total="ordersTotal" :page-size="PAGE_SIZE"
            layout="prev, pager, next, total" class="pager" @current-change="loadOrders" />
        </el-tab-pane>

        <!-- 用户管理：admin -->
        <el-tab-pane v-if="auth.isAdmin" label="用户管理" name="users">
          <div class="mb user-filter">
            <el-select v-model="userRole" placeholder="全部角色" clearable style="width:150px" @change="() => { usersPage = 1; loadUsers() }">
              <el-option label="学生" value="student" /><el-option label="教师" value="teacher" /><el-option label="管理员" value="admin" />
            </el-select>
            <el-input v-model="userKeyword" placeholder="用户名/昵称搜索" clearable style="width:220px" @keyup.enter="() => { usersPage = 1; loadUsers() }" @clear="() => { usersPage = 1; loadUsers() }" />
            <el-button type="primary" @click="() => { usersPage = 1; loadUsers() }">查询</el-button>
          </div>
          <el-table :data="users" stripe style="width:100%">
            <el-table-column prop="username" label="用户名" width="130" />
            <el-table-column prop="nickname" label="昵称" width="130" />
            <el-table-column prop="major" label="专业" min-width="120" />
            <el-table-column label="角色" width="150">
              <template #default="{ row }">
                <el-select :model-value="row.role" size="small" style="width:110px" @change="(v) => changeUser(row, { role: v })">
                  <el-option label="学生" value="student" /><el-option label="教师" value="teacher" /><el-option label="管理员" value="admin" />
                </el-select>
              </template>
            </el-table-column>
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-switch :model-value="row.status === 1" @change="(v) => changeUser(row, { status: v ? 1 : 0 })" />
              </template>
            </el-table-column>
            <el-table-column label="操作" width="120">
              <template #default="{ row }"><el-button size="small" @click="resetPwd(row)">重置密码</el-button></template>
            </el-table-column>
          </el-table>
          <el-pagination v-model:current-page="usersPage" :total="usersTotal" :page-size="PAGE_SIZE"
            layout="prev, pager, next, total" class="pager" @current-change="loadUsers" />
        </el-tab-pane>
      </el-tabs>
    </el-card>

    <!-- 课程编辑弹窗 -->
    <el-dialog v-model="courseVisible" :title="courseForm.id ? '编辑课程' : '新建课程'" width="min(640px, 94vw)">
      <el-form :model="courseForm" label-width="86px">
        <el-form-item label="标题"><el-input v-model="courseForm.title" /></el-form-item>
        <el-form-item label="类别">
          <el-select v-model="courseForm.category"><el-option v-for="c in ['理论', '实训', '认证']" :key="c" :label="c" :value="c" /></el-select>
        </el-form-item>
        <el-form-item label="技术体系"><el-input v-model="courseForm.tech_system" placeholder="如 AI / 大数据 / 云计算" /></el-form-item>
        <el-form-item label="技术方向"><el-input v-model="courseForm.direction" placeholder="如 机器学习" /></el-form-item>
        <el-form-item label="等级">
          <el-select v-model="courseForm.level"><el-option v-for="c in ['入门', '进阶', '高级']" :key="c" :label="c" :value="c" /></el-select>
        </el-form-item>
        <el-form-item label="讲师">
          <el-select v-model="courseForm.teacher_id" placeholder="选择讲师" :disabled="auth.isTeacher">
            <el-option v-for="t in teachers" :key="t.id" :label="t.name" :value="t.id" />
          </el-select>
        </el-form-item>
        <el-form-item label="课程类型">
          <el-select v-model="courseForm.kind">
            <el-option label="普通课程" value="normal" />
            <el-option label="实训课" value="practice" />
          </el-select>
        </el-form-item>
        <el-form-item label="收费方式">
          <el-radio-group v-model="courseForm.enroll_mode">
            <el-radio-button value="open">不收费</el-radio-button>
            <el-radio-button value="paid">收费</el-radio-button>
            <el-radio-button value="redeem">课程兑换</el-radio-button>
          </el-radio-group>
          <el-input-number v-if="courseForm.enroll_mode === 'paid'" v-model="courseForm.price" :min="0.01" :precision="2" style="margin-left:12px" />
          <span v-if="courseForm.enroll_mode === 'redeem'" class="meta-inline">学生凭老师生成的兑换码报名（保存后在课程列表点「兑换码」管理）</span>
        </el-form-item>
        <el-form-item label="简介"><el-input v-model="courseForm.intro" type="textarea" :rows="3" /></el-form-item>
        <el-form-item label="封面图">
          <div class="cover-edit">
            <img v-if="courseForm.cover_url" :src="courseForm.cover_url" class="cover-preview" alt="课程封面" />
            <div class="cover-actions">
              <el-upload action="/api/upload/cover" :headers="uploadHeaders" name="file" :show-file-list="false"
                accept=".jpg,.jpeg,.png,.webp" :on-success="onCoverSuccess" :on-error="onCoverError">
                <el-button size="small" type="primary" plain>上传封面</el-button>
              </el-upload>
              <el-button v-if="courseForm.cover_url" size="small" link type="danger" @click="courseForm.cover_url = ''">清除</el-button>
            </div>
            <el-input v-model="courseForm.cover_url" size="small" placeholder="上传后自动填入，也可以直接粘贴图片 URL" />
          </div>
        </el-form-item>
        <el-form-item label="章节">
          <div class="chapters">
            <div v-for="(ch, i) in courseForm.chapters" :key="i" class="ch-block">
              <div class="ch-row">
                <el-input v-model="ch.title" placeholder="章节标题" />
                <el-input-number v-model="ch.duration_minutes" :min="0" :max="600" controls-position="right" placeholder="分钟" />
                <el-button link :disabled="i === 0" @click="moveChapter(i, -1)">上移</el-button>
                <el-button link :disabled="i === courseForm.chapters.length - 1" @click="moveChapter(i, 1)">下移</el-button>
                <el-button type="danger" link @click="courseForm.chapters.splice(i, 1)">删除</el-button>
              </div>
              <div class="ch-row">
                <el-input v-model="ch.video_url" size="small" placeholder="视频地址（可空，填了学生端目录里能直接播放）" />
                <el-input v-model="ch.doc_url" size="small" placeholder="文档地址（可空）" />
              </div>
            </div>
            <el-button link type="primary" @click="courseForm.chapters.push({ title: '', sort: courseForm.chapters.length + 1, duration_minutes: 0, video_url: '', doc_url: '' })">+ 添加章节</el-button>
          </div>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="courseVisible = false">取消</el-button>
        <el-button type="primary" :loading="courseSaving" @click="saveCourse">保存</el-button>
      </template>
    </el-dialog>

    <!-- 兑换码管理弹窗（单码+时效）：当前码大字展示、生成/重置、停用、兑换名单 -->
    <el-dialog v-model="redeemVisible" :title="`兑换码管理 · ${redeemCourse?.title || ''}`" width="min(620px, 94vw)">
      <template v-if="redeemCurrent">
        <div class="redeem-code-big">{{ redeemCurrent.code }}</div>
        <p class="meta center">状态：{{ redeemCurrent.status === 'active' ? '有效' : redeemCurrent.status }} ·
          到期：{{ redeemCurrent.expires_at ? fmtTime(redeemCurrent.expires_at) : '不限期' }} ·
          已兑换 {{ redeemList.length }} 人</p>
      </template>
      <el-empty v-else description="尚未生成兑换码" :image-size="48" />
      <div class="redeem-actions">
        <el-date-picker v-model="redeemExpires" type="datetime" placeholder="选择到期时间（可空=不限期）" value-format="YYYY-MM-DDTHH:mm:ss" style="flex:1" />
        <el-button type="primary" :loading="redeemBusy" @click="generateRedeem">{{ redeemCurrent ? '重置兑换码' : '生成兑换码' }}</el-button>
        <el-button v-if="redeemCurrent" type="warning" plain :loading="redeemBusy" @click="disableRedeem">停用</el-button>
      </div>
      <p class="meta">重置后旧码立即作废；有效期内任意学生凭此码在课程详情页兑换报名，不限人数。</p>
      <el-table v-if="redeemList.length" :data="redeemList" stripe style="width:100%;margin-top:10px">
        <el-table-column prop="student_name" label="学生" min-width="120" />
        <el-table-column prop="username" label="账号" min-width="120" />
        <el-table-column label="兑换时间" min-width="160">
          <template #default="{ row }">{{ fmtTime(row.redeemed_at) }}</template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 学员名单弹窗（审计#19） -->
    <el-dialog v-model="learnersVisible" :title="`学员名单 · ${learnersCourse?.title || ''}`" width="min(680px, 94vw)">
      <el-empty v-if="learners.length === 0" description="暂无学员选课" :image-size="56" />
      <el-table v-else :data="learners" stripe style="width:100%">
        <el-table-column prop="nickname" label="学员" min-width="120" />
        <el-table-column prop="username" label="账号" min-width="110" />
        <el-table-column label="进度" width="90"><template #default="{ row }">{{ Math.round(row.progress) }}%</template></el-table-column>
        <el-table-column prop="study_minutes" label="时长(分钟)" width="100" />
        <el-table-column prop="status" label="状态" width="90" />
        <el-table-column label="最近学习" min-width="140"><template #default="{ row }">{{ fmtTime(row.updated_at) }}</template></el-table-column>
        <el-table-column v-if="learnersCourse?.kind === 'practice'" label="实训" width="110">
          <template #default="{ row }">
            <el-button size="small" type="primary" plain :loading="submissionLoadingId === row.user_id" @click="openSubmission(row)">提交情况</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 提交情况弹窗（实训课学员）：内容与实训页老师详情共用 PracticeRecordDetail 组件 -->
    <el-dialog v-model="submissionVisible" :title="`提交情况 · ${submissionRecord?.student_name || ''}`" width="min(680px, 94vw)" append-to-body>
      <PracticeRecordDetail v-if="submissionRecord" :record="submissionRecord" />
    </el-dialog>

    <!-- 讲师编辑弹窗 -->
    <el-dialog v-model="teacherVisible" :title="teacherForm.id ? '编辑讲师' : '新建讲师'" width="min(520px, 94vw)">
      <el-form :model="teacherForm" label-width="80px">
        <el-form-item label="姓名"><el-input v-model="teacherForm.name" /></el-form-item>
        <el-form-item label="职称"><el-input v-model="teacherForm.title" /></el-form-item>
        <el-form-item label="机构"><el-input v-model="teacherForm.org" /></el-form-item>
        <el-form-item label="简介"><el-input v-model="teacherForm.bio" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="teacherVisible = false">取消</el-button>
        <el-button type="primary" :loading="teacherSaving" @click="saveTeacher">保存</el-button>
      </template>
    </el-dialog>

    <!-- 职位编辑弹窗 -->
    <el-dialog v-model="jobVisible" :title="jobForm.id ? '编辑职位' : '新建职位'" width="min(600px, 94vw)">
      <el-form :model="jobForm" label-width="86px">
        <el-form-item label="职位名"><el-input v-model="jobForm.title" /></el-form-item>
        <el-form-item label="公司"><el-input v-model="jobForm.company_name" /></el-form-item>
        <el-form-item label="公司介绍"><el-input v-model="jobForm.company_intro" type="textarea" :rows="2" /></el-form-item>
        <el-form-item label="分类"><el-input v-model="jobForm.category" placeholder="如 后端开发" /></el-form-item>
        <el-form-item label="城市"><el-input v-model="jobForm.city" /></el-form-item>
        <el-form-item label="薪资"><el-input v-model="jobForm.salary" placeholder="如 200-300元/天" /></el-form-item>
        <el-form-item label="岗位职责"><el-input v-model="jobForm.duties" type="textarea" :rows="3" /></el-form-item>
        <el-form-item label="任职要求"><el-input v-model="jobForm.requirements" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="jobVisible = false">取消</el-button>
        <el-button type="primary" :loading="jobSaving" @click="saveJob">保存</el-button>
      </template>
    </el-dialog>

    <!-- 申请审核弹窗 -->
    <el-dialog v-model="reviewVisible" title="审核职位申请" width="min(480px, 94vw)">
      <el-form label-width="80px">
        <el-form-item label="结论">
          <el-radio-group v-model="reviewForm.status">
            <el-radio value="通过">通过</el-radio>
            <el-radio value="拒绝">拒绝</el-radio>
            <el-radio value="待定">待定</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="评语"><el-input v-model="reviewForm.review_remark" type="textarea" :rows="3" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reviewVisible = false">取消</el-button>
        <el-button type="primary" :loading="reviewSaving" @click="saveReview">提交审核</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminApi, courseApi, jobApi, practiceApi, redeemApi } from '../api'
import PracticeRecordDetail from '../components/PracticeRecordDetail.vue'
import { useAuthStore } from '../store/auth'

// 登录状态仓库，用于按管理员/教师角色控制页签与按钮可见范围
const auth = useAuthStore()
const route = useRoute()
// 当前激活的管理页签，默认课程管理
const tab = ref('courses')
// 各管理列表数据：课程、讲师、职位、职位申请、订单、用户
const courses = ref([])
const teachers = ref([])
const jobs = ref([])
const applications = ref([])
const orders = ref([])
const users = ref([])
// 教师归属过滤：教师在课程管理里只看到自己名下的课程（后端另有 403 归属校验兜底，管理员不限）
const myTeacherId = computed(() => teachers.value.find((t) => t.user_id === auth.user?.id)?.id ?? null)
const visibleCourses = computed(() => (auth.isTeacher ? courses.value.filter((c) => c.teacher_id === myTeacherId.value) : courses.value))
// 订单状态筛选、用户角色筛选与用户搜索关键词
const orderStatus = ref('')
const userRole = ref('')
const userKeyword = ref('')

// 后台分页状态（审计#29）：用户/订单/申请改服务端分页，每页 20 条
const PAGE_SIZE = 20
const usersPage = ref(1)
const usersTotal = ref(0)
const ordersPage = ref(1)
const ordersTotal = ref(0)
const appsPage = ref(1)
const appsTotal = ref(0)

// 加载课程列表（含已下架课程，size 走满接口上限 200）供课程管理与上下架操作
async function loadCourses() {
  const res = await courseApi.list({ include_offline: true, size: 200 })
  courses.value = res.items || []
}
// 加载讲师列表
async function loadTeachers() { teachers.value = await adminApi.listTeachers() }
// 加载职位列表（含已下架职位，size 走满接口上限 200）
async function loadJobs() {
  const res = await jobApi.list({ include_offline: true, size: 200 })
  jobs.value = res.items || []
}
// 加载职位申请列表供审核（服务端分页）
async function loadApplications() {
  const res = await adminApi.listApplications({ page: appsPage.value, size: PAGE_SIZE })
  applications.value = res.items || []
  appsTotal.value = res.total || 0
}
// 加载订单列表（服务端分页），有状态筛选时才带 status 参数；换筛选时由 @change 触发本函数并回到第一页
async function loadOrders() {
  const p = { page: ordersPage.value, size: PAGE_SIZE }
  if (orderStatus.value) p.status = orderStatus.value
  const res = await adminApi.listOrders(p)
  orders.value = res.items || []
  ordersTotal.value = res.total || 0
}
// 按角色与关键词筛选加载用户列表（服务端分页），未选的筛选条件不传给后端
async function loadUsers() {
  const p = { page: usersPage.value, size: PAGE_SIZE }
  if (userRole.value) p.role = userRole.value
  if (userKeyword.value) p.keyword = userKeyword.value
  const res = await adminApi.listUsers(p)
  users.value = res.items || []
  usersTotal.value = res.total || 0
}

// ---- 课程 ----
// 课程编辑弹窗显隐与课程表单（id 为空表示新建，chapters 为章节编辑列表）
const courseVisible = ref(false)
const courseForm = reactive({ id: null, title: '', category: '理论', tech_system: '', direction: '', level: '入门', kind: 'normal', enroll_mode: 'open', is_free: true, price: 0, intro: '', cover_url: '', teacher_id: null, chapters: [] })

// 封面上传请求头：el-upload 走自己的请求通道，不经 axios 拦截器，这里手动带上登录令牌
const uploadHeaders = computed(() => ({ Authorization: `Bearer ${localStorage.getItem('edu_token') || ''}` }))

// 封面上传成功：把后端返回的地址写入表单，保存课程时随 cover_url 一起提交
function onCoverSuccess(res) {
  if (res && res.url) { courseForm.cover_url = res.url; ElMessage.success('封面上传成功') }
  else ElMessage.error('上传响应异常，请重试')
}

// 封面上传失败：透出后端给的原因（如格式不支持/超过 5MB/无权限）
function onCoverError(err) {
  let msg = '封面上传失败'
  try { const body = JSON.parse(err.message || '{}'); if (body.detail) msg = body.detail } catch { /* 保持默认提示 */ }
  ElMessage.error(msg)
}

// 打开课程弹窗：编辑时先拉课程详情回填已有章节（含 id，保存时后端原地更新保留 id，审计#5），不传则初始化新建表单
async function openCourse(row) {
  // 讲师列表在页面挂载时异步加载；若用户抢先点「新建课程」，须先等列表回来，
  // 否则教师的禁用讲师选择框会留空且无法补选，表单将一直无法保存。
  if (!teachers.value.length) await loadTeachers()
  if (row) {
    const detail = await courseApi.detail(row.id)
    Object.assign(courseForm, {
      id: row.id, title: row.title, category: row.category, tech_system: row.tech_system || '', direction: row.direction || '', level: row.level || '入门', kind: row.kind || 'normal', enroll_mode: row.enroll_mode || (row.is_free ? 'open' : 'paid'), is_free: row.is_free, price: row.price, intro: row.intro || '', cover_url: row.cover_url || '', teacher_id: row.teacher_id,
      chapters: (detail.chapters || []).map((ch) => ({ id: ch.id, title: ch.title, sort: ch.sort, duration_minutes: ch.duration_minutes, video_url: ch.video_url || '', doc_url: ch.doc_url || '' }))
    })
  } else {
    Object.assign(courseForm, { id: null, title: '', category: '理论', tech_system: '', direction: '', level: '入门', kind: 'normal', enroll_mode: 'open', is_free: true, price: 0, intro: '', cover_url: '', teacher_id: auth.isTeacher && myTeacherId.value ? myTeacherId.value : (teachers.value[0]?.id || null), chapters: [{ title: '', sort: 1, duration_minutes: 0, video_url: '', doc_url: '' }] })
  }
  courseVisible.value = true
}

// 章节上下移（审计#21）：保存时按行序重排 sort，移动行即调整顺序
function moveChapter(i, delta) {
  const j = i + delta
  if (j < 0 || j >= courseForm.chapters.length) return
  const arr = courseForm.chapters
  ;[arr[i], arr[j]] = [arr[j], arr[i]]
}

// 课程保存中标志（审计#28）：请求未回前按钮 loading 且函数入口拦截重复调用，防连点双写
const courseSaving = ref(false)

// 保存课程：校验标题与讲师必填，过滤无标题章节并重排序号后提交；
// 后端若因「章节减少超过一半」拒绝（审计#5 缩减保护），二次确认后带 confirm_shrink 重提
async function saveCourse() {
  if (courseSaving.value) return
  if (!courseForm.title || !courseForm.teacher_id) return ElMessage.warning('标题和讲师必填')
  courseSaving.value = true
  try {
    const payload = { ...courseForm, is_free: courseForm.enroll_mode === 'open', price: courseForm.enroll_mode === 'paid' ? courseForm.price : 0, chapters: courseForm.chapters.filter((c) => c.title).map((c, i) => ({ ...c, sort: i + 1, video_url: c.video_url || null, doc_url: c.doc_url || null })) }
    delete payload.id
    try {
      if (courseForm.id) await courseApi.update(courseForm.id, payload)
      else await courseApi.create(payload)
    } catch (e) {
      const detail = e?.response?.data?.detail || ''
      if (courseForm.id && typeof detail === 'string' && detail.includes('章节将从')) {
        await ElMessageBox.confirm(detail + '。确认要这样保存吗？', '章节大幅减少确认', { type: 'warning' })
        await courseApi.update(courseForm.id, { ...payload, confirm_shrink: true })
      } else {
        throw e
      }
    }
    ElMessage.success('已保存')
    courseVisible.value = false
    loadCourses()
  } finally {
    courseSaving.value = false
  }
}

// ---- 兑换码管理（单码+时效） ----
const redeemVisible = ref(false)
const redeemCourse = ref(null)
const redeemCurrent = ref(null)
const redeemList = ref([])
const redeemExpires = ref(null)
const redeemBusy = ref(false)
async function openRedeem(row) {
  redeemCourse.value = row
  redeemExpires.value = null
  await refreshRedeem()
  redeemVisible.value = true
}
async function refreshRedeem() {
  const res = await redeemApi.current(redeemCourse.value.id)
  redeemCurrent.value = res.current
  redeemList.value = res.redemptions || []
}
async function generateRedeem() {
  if (redeemCurrent.value) {
    await ElMessageBox.confirm('生成新码会立即作废当前兑换码，确认重置？', '重置兑换码', { type: 'warning' })
  }
  redeemBusy.value = true
  try {
    await redeemApi.generate(redeemCourse.value.id, { expires_at: redeemExpires.value || null })
    await refreshRedeem()
    ElMessage.success('兑换码已生成')
  } finally { redeemBusy.value = false }
}
async function disableRedeem() {
  await ElMessageBox.confirm('停用后学生无法再凭此码兑换（已报名的不受影响），确认停用？', '停用兑换码', { type: 'warning' })
  redeemBusy.value = true
  try {
    await redeemApi.disable(redeemCourse.value.id)
    await refreshRedeem()
    ElMessage.success('已停用')
  } finally { redeemBusy.value = false }
}

// 切换课程上下架状态（上架 1 / 下架 0），成功后刷新列表
async function shelfCourse(row) {
  const res = await adminApi.shelfCourse(row.id, row.status === 1 ? 0 : 1)
  ElMessage.success(res.msg)
  loadCourses()
}

// 删除课程：二次确认后删除并刷新列表
async function removeCourse(row) {
  await ElMessageBox.confirm(`确认删除课程「${row.title}」？`, '提示', { type: 'warning' })
  await courseApi.remove(row.id)
  ElMessage.success('已删除')
  loadCourses()
}

// ---- 学员名单（审计#19） ----
// 学员弹窗显隐、当前查看的课程与学员列表
const learnersVisible = ref(false)
const learnersCourse = ref(null)
const learners = ref([])

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 打开学员名单：拉该课程学员（教师限本人课程，后端做归属校验）
async function openLearners(row) {
  learnersCourse.value = row
  const res = await courseApi.learners(row.id)
  learners.value = res.items || []
  learnersVisible.value = true
}

// ---- 提交情况（实训课学员） ----
// 拉本课全部实训记录、按 student_id 与学员行 user_id 匹配；无记录说明该生只报了名还没选项目
const submissionVisible = ref(false)
const submissionRecord = ref(null)
const submissionLoadingId = ref(null)

async function openSubmission(row) {
  submissionLoadingId.value = row.user_id
  try {
    const res = await practiceApi.courseRecords(learnersCourse.value.id)
    const rec = (res.items || []).find((r) => r.student_id === row.user_id)
    if (!rec) return ElMessage.info('该生尚未开始实训')
    submissionRecord.value = rec
    submissionVisible.value = true
  } catch (e) {
    ElMessage.error(e?.response?.data?.detail || '加载提交情况失败')
  } finally {
    submissionLoadingId.value = null
  }
}

// ---- 讲师 ----
// 讲师编辑弹窗显隐与讲师表单（id 为空表示新建）
const teacherVisible = ref(false)
const teacherForm = reactive({ id: null, name: '', title: '', org: '', bio: '' })

// 打开讲师弹窗：传入行数据则回填为编辑，不传则初始化空表单新建
function openTeacher(row) {
  Object.assign(teacherForm, row ? { ...row } : { id: null, name: '', title: '', org: '', bio: '' })
  teacherVisible.value = true
}

// 讲师保存中标志（审计#28 防重复提交）
const teacherSaving = ref(false)

// 保存讲师：校验姓名必填后，按有无 id 走更新或新建，成功后刷新讲师列表
async function saveTeacher() {
  if (teacherSaving.value) return
  if (!teacherForm.name) return ElMessage.warning('姓名必填')
  teacherSaving.value = true
  try {
    const payload = { name: teacherForm.name, title: teacherForm.title, org: teacherForm.org, bio: teacherForm.bio }
    if (teacherForm.id) await adminApi.updateTeacher(teacherForm.id, payload)
    else await adminApi.createTeacher(payload)
    ElMessage.success('已保存')
    teacherVisible.value = false
    loadTeachers()
  } finally {
    teacherSaving.value = false
  }
}

// 删除讲师：二次确认后删除并刷新列表
async function removeTeacher(row) {
  await ElMessageBox.confirm(`确认删除讲师「${row.name}」？`, '提示', { type: 'warning' })
  await adminApi.removeTeacher(row.id)
  ElMessage.success('已删除')
  loadTeachers()
}

// ---- 职位 ----
// 职位编辑弹窗显隐与职位表单（id 为空表示新建）
const jobVisible = ref(false)
const jobForm = reactive({ id: null, title: '', company_name: '', company_intro: '', category: '', city: '', salary: '', duties: '', requirements: '' })

// 打开职位弹窗：传入行数据则回填为编辑，不传则初始化空表单新建
function openJob(row) {
  Object.assign(jobForm, row ? { ...row } : { id: null, title: '', company_name: '', company_intro: '', category: '', city: '', salary: '', duties: '', requirements: '' })
  jobVisible.value = true
}

// 职位保存中标志（审计#28 防重复提交）
const jobSaving = ref(false)

// 保存职位：校验职位名与公司必填，剔除 id/状态/创建时间等非提交字段后，按有无 id 走更新或新建，成功后刷新列表
async function saveJob() {
  if (jobSaving.value) return
  if (!jobForm.title || !jobForm.company_name) return ElMessage.warning('职位名和公司必填')
  jobSaving.value = true
  try {
    const payload = { ...jobForm }
    delete payload.id
    delete payload.status
    delete payload.created_at
    if (jobForm.id) await jobApi.update(jobForm.id, payload)
    else await jobApi.create(payload)
    ElMessage.success('已保存')
    jobVisible.value = false
    loadJobs()
  } finally {
    jobSaving.value = false
  }
}

// 切换职位上下架状态（上架 1 / 下架 0），成功后刷新列表
async function shelfJob(row) {
  const res = await adminApi.shelfJob(row.id, row.status === 1 ? 0 : 1)
  ElMessage.success(res.msg)
  loadJobs()
}

// 删除职位：二次确认后删除并刷新列表
async function removeJob(row) {
  await ElMessageBox.confirm(`确认删除职位「${row.title}」？`, '提示', { type: 'warning' })
  await jobApi.remove(row.id)
  ElMessage.success('已删除')
  loadJobs()
}

// ---- 申请审核 ----
// 申请审核弹窗显隐与审核表单（申请 ID、审核结论与评语）
const reviewVisible = ref(false)
const reviewForm = reactive({ id: null, status: '通过', review_remark: '' })

// 打开审核弹窗：回填该申请；原状态为待审核时结论默认预选“通过”，否则回填原结论与评语
function openReview(row) {
  Object.assign(reviewForm, { id: row.id, status: row.status === '待审核' ? '通过' : row.status, review_remark: row.review_remark || '' })
  reviewVisible.value = true
}

// 审核提交中标志（审计#28 防重复提交）
const reviewSaving = ref(false)

// 提交审核结论与评语，成功后关弹窗并刷新申请列表
async function saveReview() {
  if (reviewSaving.value) return
  reviewSaving.value = true
  try {
    await adminApi.reviewApplication(reviewForm.id, { status: reviewForm.status, review_remark: reviewForm.review_remark })
    ElMessage.success('审核已提交')
    reviewVisible.value = false
    loadApplications()
  } finally {
    reviewSaving.value = false
  }
}

// ---- 订单 / 用户 ----
// 订单状态下拉只给合法下一步（与后端流转表一致，审计#10）：终态只剩自身
const ORDER_NEXT = { 待支付: ['已支付', '已取消'], 已支付: ['已退款'], 已取消: [], 已退款: [] }
function orderOptions(row) { return [row.status, ...(ORDER_NEXT[row.status] || [])] }

// 修改订单状态（后端同步联动学习记录：退款冻结、支付补建），成功后刷新订单列表
async function changeOrderStatus(row, status) {
  await adminApi.updateOrder(row.id, status)
  ElMessage.success('订单状态已更新')
  loadOrders()
}

// 修改用户：以该行现有字段为基础合并本次变更（角色或启停状态），提交后刷新用户列表
async function changeUser(row, patch) {
  const payload = { nickname: row.nickname, major: row.major, role: row.role, status: row.status, email: row.email, phone: row.phone, ...patch }
  await adminApi.updateUser(row.id, payload)
  ElMessage.success('已更新')
  loadUsers()
}

// 重置用户密码：弹窗输入新密码（默认预填 123456）后提交重置接口
async function resetPwd(row) {
  const { value } = await ElMessageBox.prompt(`为用户「${row.username}」设置新密码`, '重置密码', { inputValue: '123456' })
  await adminApi.resetPassword(row.id, value)
  ElMessage.success('密码已重置')
}

// 页面挂载时加载课程、讲师、职位；申请审核教师也能看（限本人职位）；订单、用户仅管理员加载
onMounted(async () => {
  loadTeachers()
  loadJobs()
  if (auth.canManage) loadApplications()
  if (auth.isAdmin) {
    loadOrders()
    loadUsers()
  }
  await loadCourses()
  // 教学待办的学情预警跳入（/admin?learners_course=课程id）：课程加载完后直接打开该课学员名单
  const want = Number(route.query.learners_course)
  if (want > 0) {
    const row = courses.value.find((c) => c.id === want)
    if (row) openLearners(row)
  }
})
</script>

<style scoped>
.mb { margin-bottom: 12px; }
.user-filter { display: flex; gap: 10px; flex-wrap: wrap; }
.chapters { width: 100%; max-height: 260px; overflow-y: auto; padding-right: 4px; }
.ch-row { display: flex; gap: 8px; margin-bottom: 8px; align-items: center; }
.cover-edit { display: flex; flex-direction: column; gap: 8px; width: 100%; }
.cover-preview { width: 200px; height: 96px; object-fit: cover; border-radius: 8px; border: 1px solid #e3e3e6; }
.cover-actions { display: flex; gap: 10px; align-items: center; }
.ch-row .el-input { flex: 1; }

.meta { color: var(--el-text-color-secondary); font-size: 13px; }
.redeem-code-big { font-size: 40px; font-weight: 700; letter-spacing: 6px; text-align: center; font-family: Consolas, Menlo, monospace; padding: 10px 0 4px; }
.center { text-align: center; }
.redeem-actions { display: flex; gap: 10px; align-items: center; margin: 16px 0 8px; }
.meta-inline { margin-left: 12px; color: var(--el-text-color-secondary); font-size: 13px; }
</style>
