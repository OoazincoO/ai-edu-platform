<!-- 页面用途：个人中心，维护个人资料（昵称/头像/专业/邮箱/电话）并支持修改登录密码 -->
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
      </el-col>
    </el-row>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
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
</style>
