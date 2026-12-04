<!-- 页面用途：个人中心，维护个人资料（昵称/头像/专业/邮箱/电话）、修改登录密码，学生可在此申请教师身份 -->
<template>
  <div class="page">
    <el-row :gutter="16">
      <el-col :xs="24" :md="12">
        <el-card>
          <h3 class="m0">个人资料</h3>
          <el-form :model="profile" label-width="80px">
            <el-form-item label="用户名"><el-input :model-value="auth.user?.username" disabled /></el-form-item>
            <el-form-item label="角色"><el-tag>{{ auth.roleName }}</el-tag></el-form-item>
            <el-form-item label="昵称"><el-input v-model="profile.nickname" /></el-form-item>
            <el-form-item label="头像URL"><el-input v-model="profile.avatar_url" placeholder="https://…" /></el-form-item>
            <el-form-item label="专业"><el-input v-model="profile.major" /></el-form-item>
            <el-form-item label="邮箱"><el-input v-model="profile.email" /></el-form-item>
            <el-form-item label="电话"><el-input v-model="profile.phone" /></el-form-item>
            <el-form-item><el-button type="primary" :loading="saving" @click="saveProfile">保存资料</el-button></el-form-item>
          </el-form>
        </el-card>
      </el-col>
      <el-col :xs="24" :md="12">
        <el-card>
          <h3 class="m0">修改密码</h3>
          <el-form :model="pwd" label-width="80px">
            <el-form-item label="原密码"><el-input v-model="pwd.old_password" type="password" show-password /></el-form-item>
            <el-form-item label="新密码"><el-input v-model="pwd.new_password" type="password" show-password /></el-form-item>
            <el-form-item><el-button type="primary" :loading="changing" @click="savePassword">修改密码</el-button></el-form-item>
          </el-form>
          <el-alert type="info" :closable="false" title="忘记密码请联系管理员重置（后台用户管理）。" />
        </el-card>
        <!-- 教师身份申请：仅学生可见；注册默认学生，教师身份须申请并经管理员审核 -->
        <el-card v-if="auth.user?.role === 'student'">
          <h3 class="m0">申请教师身份</h3>
          <el-alert v-if="applyStatus === 'pending'" type="info" :closable="false"
            title="申请已提交，等待管理员审核，结果会通过站内通知告知。" />
          <el-alert v-else-if="applyStatus === 'rejected'" type="warning" :closable="false"
            title="上次申请未获通过，可完善理由后重新申请。" class="mb" />
          <el-form v-if="applyStatus !== 'pending'" label-width="80px">
            <el-form-item label="申请理由">
              <el-input v-model="applyReason" type="textarea" :rows="3" maxlength="500" show-word-limit
                placeholder="简单说明你的教学背景与开课计划（2–500 字）" />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="applying" @click="submitApply">
                {{ applyStatus === 'rejected' ? '重新申请' : '提交申请' }}
              </el-button>
            </el-form-item>
          </el-form>
          <p v-if="applyStatus === 'pending' && auth.user?.role_apply_reason" class="reason">
            已提交理由：{{ auth.user.role_apply_reason }}
          </p>
        </el-card>
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { authApi } from '../api'
import { useAuthStore } from '../store/auth'

// 登录状态仓库，用于显示用户名/角色并在保存资料后同步最新用户信息
const auth = useAuthStore()
// 资料保存、密码修改各自的提交加载状态
const saving = ref(false)
const changing = ref(false)
// 个人资料表单：昵称、头像地址、专业、邮箱、电话
const profile = reactive({ nickname: '', avatar_url: '', major: '', email: '', phone: '' })
// 修改密码表单：原密码与新密码
const pwd = reactive({ old_password: '', new_password: '' })
// 教师身份申请：状态取自当前用户（none/pending/rejected），理由输入与提交加载状态
const applyReason = ref('')
const applying = ref(false)
const applyStatus = computed(() => auth.user?.role_apply_status || 'none')

// 页面挂载时拉取最新用户信息并回填资料表单
onMounted(async () => {
  const u = await auth.fetchMe()
  Object.assign(profile, {
    nickname: u.nickname || '', avatar_url: u.avatar_url || '',
    major: u.major || '', email: u.email || '', phone: u.phone || ''
  })
})

// 保存个人资料：提交后用后端返回的用户同步仓库，保证顶部用户信息立即更新
async function saveProfile() {
  saving.value = true
  try {
    const u = await authApi.updateProfile({ ...profile })
    auth.setUser(u)
    ElMessage.success('资料已保存')
  } finally { saving.value = false }
}

// 提交教师身份申请：理由至少 2 字，成功后用后端返回的用户同步仓库，状态立即变待审核
async function submitApply() {
  if (applyReason.value.trim().length < 2) return ElMessage.warning('请填写申请理由（至少 2 个字）')
  applying.value = true
  try {
    const u = await authApi.applyTeacher(applyReason.value.trim())
    auth.setUser(u)
    applyReason.value = ''
    ElMessage.success('申请已提交，等待管理员审核')
  } finally { applying.value = false }
}

// 修改密码：校验原/新密码非空后提交，成功后清空密码表单
async function savePassword() {
  if (!pwd.old_password || !pwd.new_password) return ElMessage.warning('请填写原密码和新密码')
  changing.value = true
  try {
    const res = await authApi.changePassword({ ...pwd })
    ElMessage.success(res.msg || '密码已修改')
    pwd.old_password = ''
    pwd.new_password = ''
  } finally { changing.value = false }
}
</script>

<style scoped>
.m0 { margin-top: 0; }
.el-card { margin-bottom: 16px; }
.mb { margin-bottom: 12px; }
.reason { color: var(--el-text-color-secondary); font-size: 13px; }
</style>
