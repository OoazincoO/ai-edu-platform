<!-- 页面用途：我的职位申请列表，展示已投递职位的审核进度状态与审核评语，可跳回职位详情 -->
<template>
  <div class="page">
    <el-card>
      <h3 class="m0">我的职位申请</h3>
      <el-empty v-if="apps.length === 0" description="还没有申请记录，去实习就业看看职位吧" />
      <el-table v-else :data="apps" style="width:100%" stripe>
        <el-table-column prop="job_title" label="职位" min-width="160" />
        <el-table-column prop="company_name" label="公司" min-width="140" />
        <el-table-column label="申请时间" min-width="150">
          <template #default="{ row }">{{ fmtTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="进度状态" width="110">
          <template #default="{ row }">
            <el-tag :type="statusType(row.status)">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="review_remark" label="审核评语" min-width="160">
          <template #default="{ row }">{{ row.review_remark || '-' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90">
          <template #default="{ row }">
            <el-button link type="primary" @click="router.push(`/jobs/${row.job_id}`)">看职位</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { jobApi } from '../api'

// 路由跳转对象，用于从申请记录跳回对应职位详情
const router = useRouter()
// 当前用户的职位申请列表
const apps = ref([])

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }
// 按申请状态映射标签颜色：通过为绿、拒绝为红、待定为黄，其余为灰
function statusType(s) {
  return s === '通过' ? 'success' : s === '拒绝' ? 'danger' : s === '待定' ? 'warning' : 'info'
}

// 页面挂载时加载我的全部职位申请
onMounted(async () => { apps.value = await jobApi.myApplications() })
</script>

<style scoped>
.m0 { margin-top: 0; }
</style>
