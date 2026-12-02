<script setup lang="ts">
import {
  ChatDotRound,
  Checked,
  Document,
  FolderOpened,
  SwitchButton,
  UserFilled,
} from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed, type Component } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useUserStore } from '@/stores/user'

interface MenuItem {
  path: string
  title: string
  icon: Component
  visible: boolean
}

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

// 按当前登录用户角色动态过滤侧边栏菜单
const visibleMenus = computed<MenuItem[]>(() => {
  const allMenus: MenuItem[] = [
    {
      path: '/chat',
      title: '智能助手',
      icon: ChatDotRound,
      visible: true,
    },
    {
      path: '/knowledge-bases',
      title: '知识库管理',
      icon: FolderOpened,
      visible: true,
    },
    {
      path: '/my-hr',
      title: '我的业务',
      icon: Document,
      visible: true,
    },
    {
      path: '/approvals',
      title: '审批管理',
      icon: Checked,
      visible: userStore.isHrOrAdmin,
    },
    {
      path: '/users',
      title: '用户管理',
      icon: UserFilled,
      visible: userStore.isSystemAdmin,
    },
  ]

  return allMenus.filter((item) => item.visible)
})

const pageTitle = computed(() =>
  typeof route.meta.title === 'string' ? route.meta.title : '企业智能助手',
)

async function handleLogout(): Promise<void> {
  try {
    await ElMessageBox.confirm('确定要退出当前账号吗？', '退出登录', {
      type: 'warning',
      confirmButtonText: '退出',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }

  userStore.logout()
  ElMessage.success('已退出登录')
  await router.replace('/login')
}
</script>

<template>
  <el-container class="main-layout">
    <el-aside width="228px" class="sidebar">
      <div class="brand">
        <div class="brand-badge">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none">
            <path
              d="M12 2L14.8 9.2L22 12L14.8 14.8L12 22L9.2 14.8L2 12L9.2 9.2L12 2Z"
              fill="#60a5fa"
            />
          </svg>
        </div>
        <span class="brand-title">企业智能助手</span>
      </div>

      <el-menu
        :default-active="route.path"
        router
        background-color="transparent"
        text-color="#94a3b8"
        active-text-color="#ffffff"
        class="sidebar-menu"
      >
        <el-menu-item
          v-for="item in visibleMenus"
          :key="item.path"
          :index="item.path"
        >
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.title }}</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="topbar">
        <div class="topbar-title">{{ pageTitle }}</div>

        <div class="topbar-user">
          <el-tag
            v-for="role in userStore.userInfo?.roles ?? []"
            :key="role.role_code"
            size="small"
            effect="light"
            round
          >
            {{ role.role_name }}
          </el-tag>
          <div class="user-pill">
            <span class="user-avatar">
              {{ (userStore.userInfo?.username || 'U').slice(0, 1).toUpperCase() }}
            </span>
            <span class="username">{{ userStore.userInfo?.username }}</span>
          </div>
          <el-button
            type="danger"
            link
            :icon="SwitchButton"
            @click="handleLogout"
          >
            退出
          </el-button>
        </div>
      </el-header>

      <el-main class="content">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.main-layout {
  height: 100vh;
}

.sidebar {
  background: linear-gradient(180deg, #0f172a 0%, #111c33 100%);
  display: flex;
  flex-direction: column;
  border-right: 1px solid #1e293b;
}

.brand {
  height: 60px;
  padding: 0 18px;
  display: flex;
  align-items: center;
  gap: 10px;
  border-bottom: 1px solid rgba(148, 163, 184, 0.12);
  color: #f8fafc;
}

.brand-badge {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  background: rgba(59, 130, 246, 0.16);
  border: 1px solid rgba(96, 165, 250, 0.25);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.brand-title {
  font-size: 15px;
  font-weight: 600;
  letter-spacing: 0.01em;
}

.sidebar-menu {
  border-right: none;
  flex: 1;
  padding: 12px 10px;
}

.sidebar-menu :deep(.el-menu-item) {
  height: 42px;
  line-height: 42px;
  border-radius: 10px;
  margin-bottom: 4px;
  font-size: 14px;
  transition: all 0.18s ease;
}

.sidebar-menu :deep(.el-menu-item:hover) {
  background-color: rgba(255, 255, 255, 0.06) !important;
  color: #f8fafc !important;
}

.sidebar-menu :deep(.el-menu-item.is-active) {
  background: linear-gradient(90deg, rgba(37, 99, 235, 0.28) 0%, rgba(59, 130, 246, 0.16) 100%) !important;
  color: #ffffff !important;
  font-weight: 500;
  box-shadow: inset 0 0 0 1px rgba(96, 165, 250, 0.28);
}

.topbar {
  height: 60px;
  background: rgba(255, 255, 255, 0.88);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid #e5e7eb;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
}

.topbar-title {
  font-size: 16px;
  font-weight: 600;
  color: #0f172a;
}

.topbar-user {
  display: flex;
  align-items: center;
  gap: 12px;
}

.user-pill {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 10px 4px 4px;
  background: #f1f5f9;
  border-radius: 999px;
}

.user-avatar {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: linear-gradient(135deg, #2563eb 0%, #4f46e5 100%);
  color: #ffffff;
  font-size: 12px;
  font-weight: 600;
  display: flex;
  align-items: center;
  justify-content: center;
}

.username {
  font-size: 13px;
  font-weight: 500;
  color: #334155;
}

.content {
  background: linear-gradient(180deg, #f8fafc 0%, #f1f6fe 68%, #e4f0ff 100%);
  padding: 20px;
  overflow-y: auto;
}
</style>
