<!-- 页面用途：登录/注册页，登录成功后按 redirect 参数或默认跳回课程广场，注册成功后切回登录页签 -->
<template>
  <div class="login-wrap">
    <el-card class="login-card">
      <div class="logo-badge"><el-icon :size="26"><Reading /></el-icon></div>
      <h2 class="title">智慧教育平台</h2>
      <p class="sub">理论 · 实训 · 认证课程与实习就业 + AI 学习助手</p>
      <el-tabs v-model="tab" stretch>
        <el-tab-pane label="登录" name="login">
          <el-form :model="loginForm" label-width="0" @submit.prevent="doLogin">
            <el-form-item>
              <el-input v-model="loginForm.username" placeholder="用户名" :prefix-icon="User" size="large" />
            </el-form-item>
            <el-form-item>
              <el-input v-model="loginForm.password" type="password" placeholder="密码" :prefix-icon="Lock" size="large" show-password @keyup.enter="doLogin" />
            </el-form-item>
            <el-button type="primary" size="large" class="full" :loading="loading" @click="doLogin">登录</el-button>
          </el-form>
        </el-tab-pane>
        <el-tab-pane label="注册" name="register">
          <el-form :model="regForm" label-width="0" @submit.prevent="doRegister">
            <el-form-item><el-input v-model="regForm.username" placeholder="用户名" size="large" /></el-form-item>
            <el-form-item><el-input v-model="regForm.password" type="password" placeholder="密码" size="large" show-password /></el-form-item>
            <el-form-item><el-input v-model="regForm.nickname" placeholder="昵称（可选）" size="large" /></el-form-item>
            <el-form-item><el-input v-model="regForm.major" placeholder="专业（可选）" size="large" /></el-form-item>
            <el-form-item><el-input v-model="regForm.email" placeholder="邮箱（可选）" size="large" /></el-form-item>
            <el-button type="primary" size="large" class="full" :loading="loading" @click="doRegister">注册并去登录</el-button>
          </el-form>
          <el-alert class="tip" type="info" :closable="false" show-icon
            title="注册后默认为学生账号。教师身份不在注册时选择：登录后到「个人中心」提交教师身份申请，管理员审核通过后开通。" />
        </el-tab-pane>
      </el-tabs>
    </el-card>
  </div>
</template>

<script setup>
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { authApi } from '../api'
import { useAuthStore } from '../store/auth'

// 路由跳转、当前路由（取 redirect 回跳地址）与登录状态仓库
const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
// 当前激活的页签：login 登录 / register 注册
const tab = ref('login')
// 提交中的加载状态，避免登录/注册重复点击
const loading = ref(false)
// 登录表单：用户名与密码
const loginForm = reactive({ username: '', password: '' })
// 注册表单：用户名、密码及可选的昵称、专业、邮箱
const regForm = reactive({ username: '', password: '', nickname: '', major: '', email: '' })

// 登录：校验非空后调用仓库登录，成功后跳到 redirect 指定页或课程广场；失败提示由拦截器统一处理
async function doLogin() {
  if (!loginForm.username || !loginForm.password) return ElMessage.warning('请输入用户名和密码')
  loading.value = true
  try {
    await auth.login(loginForm.username, loginForm.password)
    ElMessage.success('登录成功')
    router.push(route.query.redirect || '/courses')
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}

// 注册：校验必填后调注册接口，成功后把用户名带回登录表单并切换到登录页签
async function doRegister() {
  if (!regForm.username || !regForm.password) return ElMessage.warning('用户名和密码必填')
  // 与后端校验口径一致（审计#3）：密码至少 6 位，邮箱填了要合格式
  if (regForm.password.length < 6) return ElMessage.warning('密码至少 6 位')
  if (regForm.email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(regForm.email)) return ElMessage.warning('邮箱格式不正确')
  loading.value = true
  try {
    await authApi.register({ ...regForm })
    ElMessage.success('注册成功，请登录')
    loginForm.username = regForm.username
    tab.value = 'login'
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}
</script>

<style scoped>
.login-wrap {
  min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 16px;
  background:
    radial-gradient(720px 420px at 12% 8%, rgba(255, 255, 255, 0.22), transparent 55%),
    radial-gradient(820px 520px at 88% 92%, rgba(6, 182, 212, 0.35), transparent 55%),
    linear-gradient(135deg, #3730a3 0%, #4f46e5 46%, #06b6d4 100%);
}
.login-card { width: 100%; max-width: 420px; border-radius: 18px; border: none; box-shadow: 0 24px 60px rgba(15, 18, 60, 0.35); }
.logo-badge {
  width: 54px; height: 54px; margin: 4px auto 10px; border-radius: 15px;
  display: flex; align-items: center; justify-content: center; color: #fff;
  background: linear-gradient(135deg, #4f46e5 0%, #06b6d4 100%);
  box-shadow: 0 10px 22px rgba(79, 70, 229, 0.4);
}
.title { text-align: center; margin: 6px 0 4px; font-size: 23px; color: #1f2430; }
.sub { text-align: center; color: #909399; font-size: 13px; margin: 0 0 10px; }
.full { width: 100%; }
.tip { margin-top: 14px; }
</style>
