<!-- 页面用途：我的学习中心，含学习记录（可改进度）、课程/职位收藏、我的订单（待支付可去支付）三个页签 -->
<template>
  <div class="page">
    <el-card>
      <el-tabs v-model="tab">
        <el-tab-pane label="学习记录" name="learning">
          <el-empty v-if="learning.length === 0" description="还没有学习记录，去课程广场选课吧" />
          <el-table v-else :data="learning" style="width:100%" stripe>
            <el-table-column prop="course_title" label="课程" min-width="180" />
            <el-table-column label="进度" min-width="220">
              <template #default="{ row }">
                <el-progress :percentage="Math.round(row.progress)" :status="row.progress >= 100 ? 'success' : ''" />
              </template>
            </el-table-column>
            <el-table-column prop="study_minutes" label="学习时长(分钟)" width="130" />
            <el-table-column prop="status" label="状态" width="90" />
            <el-table-column label="更新进度" width="230">
              <template #default="{ row }">
                <el-slider v-model="row._newProgress" :min="0" :max="100" style="width:110px;display:inline-block;vertical-align:middle" />
                <el-button size="small" type="primary" @click="saveProgress(row)">保存</el-button>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="90">
              <template #default="{ row }">
                <el-button link type="primary" @click="router.push(`/courses/${row.course_id}`)">去学习</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>

        <el-tab-pane label="我的收藏" name="favorites">
          <h4>课程收藏</h4>
          <el-empty v-if="favCourses.length === 0" description="暂无课程收藏" />
          <div class="card-grid">
            <el-card v-for="c in favCourses" :key="c.id" shadow="hover" class="clickable" @click="router.push(`/courses/${c.id}`)">
              <h4 class="m0">{{ c.title }}</h4>
              <p class="meta">{{ c.category }} · {{ c.teacher_name || '' }} · {{ c.is_free ? '免费' : '¥' + c.price }}</p>
            </el-card>
          </div>
          <h4>职位收藏</h4>
          <el-empty v-if="favJobs.length === 0" description="暂无职位收藏" />
          <div class="card-grid">
            <el-card v-for="j in favJobs" :key="j.id" shadow="hover" class="clickable" @click="router.push(`/jobs/${j.id}`)">
              <h4 class="m0">{{ j.title }}</h4>
              <p class="meta">{{ j.company_name }} · {{ j.city || '' }} · {{ j.salary || '' }}</p>
            </el-card>
          </div>
        </el-tab-pane>

        <el-tab-pane label="我的订单" name="orders">
          <el-empty v-if="orders.length === 0" description="暂无订单" />
          <el-table v-else :data="orders" style="width:100%" stripe>
            <el-table-column prop="order_no" label="订单号" min-width="170" />
            <el-table-column prop="course_title" label="课程" min-width="160" />
            <el-table-column prop="amount" label="金额" width="90">
              <template #default="{ row }">¥{{ row.amount }}</template>
            </el-table-column>
            <el-table-column prop="status" label="状态" width="90">
              <template #default="{ row }">
                <el-tag :type="row.status === '已支付' ? 'success' : row.status === '待支付' ? 'warning' : 'info'">{{ row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="下单时间" min-width="150">
              <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
            </el-table-column>
            <el-table-column label="操作" width="100">
              <template #default="{ row }">
                <el-button v-if="row.status === '待支付'" size="small" type="primary" @click="pay(row)">去支付</el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { courseApi, jobApi } from '../api'

// 路由跳转对象，用于跳课程/职位详情
const router = useRouter()
// 当前激活页签：learning 学习记录 / favorites 我的收藏 / orders 我的订单
const tab = ref('learning')
// 学习记录、课程收藏、职位收藏与订单列表
const learning = ref([])
const favCourses = ref([])
const favJobs = ref([])
const orders = ref([])

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 并行加载学习记录、两类收藏与订单；学习记录额外派生 _newProgress 供滑杆编辑新进度
async function load() {
  const [l, fc, fj, o] = await Promise.all([
    courseApi.myLearning(), courseApi.myFavorites(), jobApi.myFavorites(), courseApi.myOrders()
  ])
  learning.value = l.map((r) => ({ ...r, _newProgress: Math.round(r.progress) }))
  favCourses.value = fc
  favJobs.value = fj
  orders.value = o
}

// 保存某条学习记录的新进度，并用后端返回的记录同步该行的进度、状态与学习时长
async function saveProgress(row) {
  const rec = await courseApi.updateProgress(row.course_id, { progress: row._newProgress })
  row.progress = rec.progress
  row.status = rec.status
  row.study_minutes = rec.study_minutes
  ElMessage.success('进度已更新')
}

// 支付待支付订单：成功后重新加载全部数据并切回学习记录页签查看新课程
async function pay(row) {
  const res = await courseApi.payOrder(row.id)
  ElMessage.success(res.msg || '支付成功')
  await load()
  tab.value = 'learning'
}

// 页面挂载时加载全部数据
onMounted(load)
</script>

<style scoped>
.m0 { margin: 0 0 6px; }
.meta { color: #909399; font-size: 13px; margin: 0; }
.clickable { cursor: pointer; }
</style>
