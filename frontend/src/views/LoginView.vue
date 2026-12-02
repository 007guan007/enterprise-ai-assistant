<script setup lang="ts">
import { Lock, User } from '@element-plus/icons-vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import type { LoginRequest } from '@/api/auth'
import { useUserStore } from '@/stores/user'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()

const formRef = ref<FormInstance>()
const loading = ref(false)

// 表单数据直接对齐后端 LoginRequest 契约
const form = reactive<LoginRequest>({
  username: '',
  password: '',
})

const rules: FormRules<LoginRequest> = {
  username: [{ required: true, message: '请输入用户名', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function handleLogin(): Promise<void> {
  if (!formRef.value) return

  // 先做前端基础必填校验，不通过直接返回
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    await userStore.login(form)
    ElMessage.success('登录成功')
    // 如果是被路由守卫拦回登录页的，登录成功后跳回原目标页
    const redirect =
      typeof route.query.redirect === 'string' ? route.query.redirect : '/chat'
    await router.replace(redirect)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <el-card class="login-card" shadow="never">
      <div class="login-header">
        <div class="login-logo">
          <svg viewBox="0 0 24 24" width="24" height="24" fill="none">
            <path
              d="M12 2L14.8 9.2L22 12L14.8 14.8L12 22L9.2 14.8L2 12L9.2 9.2L12 2Z"
              fill="url(#login-spark)"
            />
            <defs>
              <linearGradient id="login-spark" x1="2" y1="2" x2="22" y2="22">
                <stop stop-color="#3b82f6" />
                <stop offset="1" stop-color="#6366f1" />
              </linearGradient>
            </defs>
          </svg>
        </div>
        <h1>企业智能助手</h1>
        <p>企业级智能知识库与业务服务平台</p>
      </div>

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        size="large"
        @keyup.enter="handleLogin"
      >
        <el-form-item prop="username">
          <el-input
            v-model="form.username"
            placeholder="请输入用户名"
            :prefix-icon="User"
            clearable
          />
        </el-form-item>

        <el-form-item prop="password">
          <el-input
            v-model="form.password"
            type="password"
            placeholder="请输入密码"
            :prefix-icon="Lock"
            show-password
          />
        </el-form-item>

        <el-form-item>
          <el-button
            type="primary"
            class="login-btn"
            :loading="loading"
            @click="handleLogin"
          >
            登 录
          </el-button>
        </el-form-item>
      </el-form>
    </el-card>
  </div>
</template>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background:
    radial-gradient(
      ellipse 80% 50% at 20% 100%,
      rgba(166, 213, 255, 0.45) 0%,
      transparent 65%
    ),
    radial-gradient(
      ellipse 75% 55% at 85% 95%,
      rgba(186, 222, 255, 0.5) 0%,
      transparent 65%
    ),
    linear-gradient(180deg, #ffffff 0%, #ffffff 42%, #eef5ff 74%, #d6eaff 100%);
  padding: 24px;
}

.login-card {
  width: 410px;
  padding: 12px 10px 4px;
  border-radius: 20px !important;
  background: rgba(255, 255, 255, 0.88) !important;
  backdrop-filter: blur(16px);
  border: 1px solid rgba(255, 255, 255, 0.9) !important;
  box-shadow:
    0 20px 45px rgba(37, 99, 235, 0.08),
    0 4px 12px rgba(15, 23, 42, 0.04) !important;
}

.login-header {
  text-align: center;
  margin-bottom: 28px;
}

.login-logo {
  width: 48px;
  height: 48px;
  margin: 0 auto 14px;
  border-radius: 14px;
  background: linear-gradient(135deg, #eff6ff 0%, #e0e7ff 100%);
  border: 1px solid rgba(59, 130, 246, 0.16);
  display: flex;
  align-items: center;
  justify-content: center;
}

.login-header h1 {
  margin: 0 0 8px;
  font-size: 22px;
  font-weight: 600;
  color: #0f172a;
  letter-spacing: -0.02em;
}

.login-header p {
  margin: 0;
  font-size: 13px;
  color: #64748b;
}

.login-btn {
  width: 100%;
  margin-top: 6px;
  height: 42px;
  font-size: 15px;
  font-weight: 500;
  border-radius: 10px;
}
</style>
