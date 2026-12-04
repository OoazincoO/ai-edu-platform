<!-- 页面用途：教师申请审核页（仅管理员），按状态查看学生提交的教师身份申请并给出通过/拒绝结论 -->
<template>
  <div class="page">
    <el-card>
      <h3 class="m0">教师身份申请审核</h3>
      <p class="hint">学生注册默认为学生身份；在这里审核通过后，其账号升级为教师并自动生成讲师档案，结果会以站内通知告知申请人。</p>
      <el-tabs v-model="status" @tab-change="onTabChange">
        <el-tab-pane label="待审核" name="pending" />
        <el-tab-pane label="已通过" name="approved" />
        <el-tab-pane label="已拒绝" name="rejected" />
      </el-tabs>
      <el-table :data="items" v-loading="loading" empty-text="暂无申请记录">
        <el-table-column label="申请人" min-width="160">
          <template #default="{ row }">{{ row.nickname || row.username }}（{{ row.username }}）</template>
        </el-table-column>
        <el-table-column prop="major" label="专业" width="140" />
        <el-table-column prop="role_apply_reason" label="申请理由" min-width="260" show-overflow-tooltip />
        <el-table-column label="申请时间" width="160">
          <template #default="{ row }">{{ fmtTime(row.role_apply_at) }}</template>
        </el-table-column>
        <el-table-column v-if="status === 'pending'" label="操作" width="100">
          <template #default="{ row }">
            <el-button size="small" type="primary" @click="openReview(row)">审核</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination v-model:current-page="page" :total="total" :page-size="PAGE_SIZE"
        layout="prev, pager, next, total" class="pager" @current-change="load" />
    </el-card>

    <!-- 审核弹窗：结论（通过/拒绝）+ 可选备注，提交后申请人收到站内通知 -->
    <el-dialog v-model="reviewVisible" title="审核教师身份申请" width="min(480px, 94vw)">
      <el-form label-width="80px">
        <el-form-item label="申请人">{{ current?.nickname || current?.username }}（{{ current?.username }}）</el-form-item>
        <el-form-item label="申请理由">{{ current?.role_apply_reason }}</el-form-item>
        <el-form-item label="审核结论">
          <el-radio-group v-model="reviewForm.status">
            <el-radio value="通过">通过</el-radio>
            <el-radio value="拒绝">拒绝</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="reviewForm.review_remark" type="textarea" :rows="2" maxlength="255"
            placeholder="可选，会随通知发给申请人" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reviewVisible = false">取消</el-button>
        <el-button type="primary" :loading="reviewSaving" @click="saveReview">提交审核</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { adminApi } from '../api'

// 列表状态：当前页签（pending/approved/rejected）、数据、总数、页码与加载标记
const PAGE_SIZE = 20
const status = ref('pending')
const items = ref([])
const total = ref(0)
const page = ref(1)
const loading = ref(false)
// 审核弹窗：是否可见、当前审核对象、结论表单与提交加载标记
const reviewVisible = ref(false)
const current = ref(null)
const reviewForm = reactive({ status: '通过', review_remark: '' })
const reviewSaving = ref(false)

// 时间显示：把 ISO 字符串整理为「YYYY-MM-DD HH:mm」
function fmtTime(t) { return t ? String(t).replace('T', ' ').slice(0, 16) : '' }

// 按当前页签与页码加载申请列表（服务端分页）
async function load() {
  loading.value = true
  try {
    const res = await adminApi.listTeacherApplications({ status: status.value, page: page.value, size: PAGE_SIZE })
    items.value = res.items
    total.value = res.total
  } finally { loading.value = false }
}

// 切换页签时回到第一页重新加载
function onTabChange() { page.value = 1; load() }

// 打开审核弹窗：记录对象并重置结论表单
function openReview(row) {
  current.value = row
  reviewForm.status = '通过'
  reviewForm.review_remark = ''
  reviewVisible.value = true
}

// 提交审核：成功后关闭弹窗并刷新列表（该条会离开待审核页签）
async function saveReview() {
  reviewSaving.value = true
  try {
    await adminApi.reviewTeacherApplication(current.value.id, { ...reviewForm })
    ElMessage.success('审核已提交，申请人将收到站内通知')
    reviewVisible.value = false
    load()
  } finally { reviewSaving.value = false }
}

onMounted(load)
</script>

<style scoped>
.m0 { margin-top: 0; }
.hint { color: var(--el-text-color-secondary); font-size: 13px; }
.pager { margin-top: 12px; justify-content: flex-end; }
</style>
