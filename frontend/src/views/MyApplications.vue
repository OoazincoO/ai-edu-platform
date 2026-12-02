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
        <el-table-column label="操作" width="210">
          <template #default="{ row }">
            <el-button link type="primary" @click="router.push(`/jobs/${row.job_id}`)">看职位</el-button>
            <el-button v-if="row.status === '拒绝'" link type="warning" @click="openResume(row, true)">改简历重新投递</el-button>
            <el-button v-else-if="['待审核', '待定'].includes(row.status)" link @click="openResume(row, false)">修改简历</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 简历编辑弹窗：待审核/待定时改简历，被拒时改完重新投递 -->
    <el-dialog v-model="resumeVisible" :title="resumeForm.reapply ? '修改简历并重新投递' : '修改简历'" width="min(560px, 94vw)">
      <el-input v-model="resumeForm.resume_text" type="textarea" :rows="8" placeholder="粘贴简历文本" />
      <el-input v-model="resumeForm.resume_url" placeholder="或填写简历文件链接（可选）" style="margin-top:10px" />
      <template #footer>
        <el-button @click="resumeVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveResume">{{ resumeForm.reapply ? '重新投递' : '保存' }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { jobApi } from '../api'

// 路由跳转对象，用于从申请记录跳回对应职位详情
const router = useRouter()
// 当前用户的职位申请列表
const apps = ref([])
// 简历编辑弹窗：目标申请、是否重新投递（被拒后）与简历内容
const resumeVisible = ref(false)
const saving = ref(false)
const resumeForm = reactive({ appId: null, jobId: null, reapply: false, resume_text: '', resume_url: '' })

// 把后端时间字符串格式化为「年-月-日 时:分」展示
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }
// 按申请状态映射标签颜色：通过为绿、拒绝为红、待定为黄，其余为灰
function statusType(s) {
  return s === '通过' ? 'success' : s === '拒绝' ? 'danger' : s === '待定' ? 'warning' : 'info'
}

// 打开简历编辑弹窗，回填现有简历
function openResume(row, reapply) {
  Object.assign(resumeForm, {
    appId: row.id, jobId: row.job_id, reapply,
    resume_text: row.resume_text || '', resume_url: row.resume_url || ''
  })
  resumeVisible.value = true
}

// 保存简历：重新投递走 apply 接口（后端对被拒申请做覆盖重置），普通修改走 resume 接口
async function saveResume() {
  if (!resumeForm.resume_text.trim() && !resumeForm.resume_url.trim()) {
    return ElMessage.warning('请填写简历文本或简历链接')
  }
  saving.value = true
  try {
    const payload = { resume_text: resumeForm.resume_text, resume_url: resumeForm.resume_url || null }
    if (resumeForm.reapply) await jobApi.apply(resumeForm.jobId, payload)
    else await jobApi.updateResume(resumeForm.appId, payload)
    ElMessage.success(resumeForm.reapply ? '已重新投递，等待审核' : '简历已更新')
    resumeVisible.value = false
    apps.value = await jobApi.myApplications()
  } finally { saving.value = false }
}

// 页面挂载时加载我的全部职位申请
onMounted(async () => { apps.value = await jobApi.myApplications() })
</script>

<style scoped>
.m0 { margin-top: 0; }
</style>
