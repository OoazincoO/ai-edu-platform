<!-- 页面用途：邮件找回密码页，两步：先填用户名+注册邮箱申请验证码，再填验证码与新密码完成重置，成功后回登录页 -->
<template>
  <div class="login-wrap">
    <div class="corner-toggle"><ThemeToggle /></div>
    <el-card class="login-card">
      <div class="logo-badge"><el-icon :size="26"><Reading /></el-icon></div>
      <h2 class="title">找回密码</h2>
      <p class="sub">验证码将发送到账号的注册邮箱，15 分钟内有效</p>

      <!-- 第一步：用户名 + 注册邮箱 → 申请验证码 -->
      <el-form v-if="step === 1" :model="form" label-width="0" @submit.prevent="doSend">
        <el-form-item>
          <el-input v-model="form.username" placeholder="用户名" :prefix-icon="User" size="large" />
        </el-form-item>
        <el-form-item>
          <el-input v-model="form.email" placeholder="注册邮箱" :prefix-icon="Message" size="large" @keyup.enter="doSend" />
        </el-form-item>
        <el-button type="primary" size="large" class="full" :loading="loading" @click="doSend">发送验证码</el-button>
      </el-form>

      <!-- 第二步：验证码 + 新密码 → 确认重置 -->
      <el-form v-else :model="form" label-width="0" @submit.prevent="doReset">
        <el-form-item>
          <div class="code-row">
            <el-input v-model="form.code" placeholder="6 位验证码" :prefix-icon="Key" size="large" maxlength="6" />
            <el-button size="large" :disabled="countdown > 0" :loading="loading" @click="doSend">
              {{ countdown > 0 ? `${countdown}s 后重发` : '重新发送' }}
            </el-button>
          </div>
        </el-form-item>
        <el-form-item>
          <el-input v-model="form.newPassword" type="password" placeholder="新密码（至少 6 位）" :prefix-icon="Lock" size="large" show-password />
        </el-form-item>
        <el-form-item>
          <el-input v-model="form.confirmPassword" type="password" placeholder="再次输入新密码" :prefix-icon="Lock" size="large" show-password @keyup.enter="doReset" />
        </el-form-item>
        <el-button type="primary" size="large" class="full" :loading="loading" @click="doReset">重置密码</el-button>
        <el-alert class="tip" type="info" :closable="false" show-icon
          title="没收到邮件？先看看垃圾箱；验证码 15 分钟内有效，连错 5 次会作废，需重新发送。" />
      </el-form>

      <p class="back-row"><a @click="router.push('/login')">‹ 返回登录</a></p>
    </el-card>
  </div>
</template>

<script setup>
import ThemeToggle from '../components/ThemeToggle.vue'
import { onBeforeUnmount, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { User, Lock, Message, Key } from '@element-plus/icons-vue'
import { authApi } from '../api'

// 路由跳转（重置成功回登录页）
const router = useRouter()
// 当前步骤：1 申请验证码 / 2 填码重置
const step = ref(1)
// 提交中的加载状态，避免重复点击
const loading = ref(false)
// 表单：两步共用一个对象，用户名与邮箱在第二步原样带回后端复核
const form = reactive({ username: '', email: '', code: '', newPassword: '', confirmPassword: '' })
// 重发倒计时（秒）：后端有 60 秒发送冷却，前端同步禁用重发按钮
const countdown = ref(0)
let timer = null

// 启动 60 秒倒计时，结束或组件卸载时清掉定时器
function startCountdown() {
  countdown.value = 60
  clearInterval(timer)
  timer = setInterval(() => {
    countdown.value -= 1
    if (countdown.value <= 0) clearInterval(timer)
  }, 1000)
}
onBeforeUnmount(() => clearInterval(timer))

// 发送验证码：后端防枚举，无论账号/邮箱是否匹配都回通用话术，所以前端
// 收到 200 就进第二步并开始倒计时；真对不上时第二步会统一提示验证码错误
async function doSend() {
  if (!form.username || !form.email) return ElMessage.warning('请输入用户名和注册邮箱')
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.email)) return ElMessage.warning('邮箱格式不正确')
  loading.value = true
  try {
    const res = await authApi.requestPasswordReset({ username: form.username, email: form.email })
    ElMessage.success(res?.message || '如账号与邮箱匹配，验证码已发送，请查收')
    step.value = 2
    startCountdown()
  } catch { /* 拦截器已提示（含 503 未开通） */ } finally { loading.value = false }
}

// 确认重置：前端先对齐后端校验口径（密码至少 6 位、两次一致），成功后回登录页用新密码登录
async function doReset() {
  if (!/^\d{6}$/.test(form.code)) return ElMessage.warning('请输入 6 位数字验证码')
  if (form.newPassword.length < 6) return ElMessage.warning('新密码至少 6 位')
  if (form.newPassword !== form.confirmPassword) return ElMessage.warning('两次输入的新密码不一致')
  loading.value = true
  try {
    const res = await authApi.confirmPasswordReset({
      username: form.username, email: form.email,
      code: form.code, new_password: form.newPassword
    })
    ElMessage.success(res?.message || '密码已重置，请用新密码登录')
    router.push('/login')
  } catch { /* 拦截器已提示 */ } finally { loading.value = false }
}
</script>

<style scoped>
.login-wrap {
  min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 16px;
  background: var(--app-bg);
}
.login-card { width: 100%; max-width: 420px; border-radius: 20px; border: 1px solid var(--app-border-light); box-shadow: 0 16px 40px rgba(0, 0, 0, 0.08); }
.logo-badge {
  width: 54px; height: 54px; margin: 4px auto 10px; border-radius: 15px;
  display: flex; align-items: center; justify-content: center; color: #fff;
  background: #0071e3;
  box-shadow: none;
}
.title { text-align: center; margin: 6px 0 4px; font-size: 24px; font-weight: 700; letter-spacing: -0.015em; color: var(--app-text); }
.sub { text-align: center; color: var(--app-text-faint); font-size: 13px; margin: 0 0 18px; }
.full { width: 100%; }
.code-row { display: flex; gap: 10px; width: 100%; }
.code-row .el-input { flex: 1; }
.tip { margin-top: 14px; }
.back-row { text-align: center; margin: 16px 0 0; }
.back-row a { color: var(--app-link); font-size: 14px; cursor: pointer; }
.back-row a:hover { text-decoration: underline; }
.corner-toggle { position: fixed; top: 14px; right: 16px; z-index: 50; }
</style>
