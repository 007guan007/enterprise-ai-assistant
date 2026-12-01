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
    <el-aside width="220px" class="sidebar">
      <div class="brand">
        <span class="brand-title">企业智能助手</span>
        <span class="brand-sub">星云科技</span>
      </div>

      <el-menu
        :default-active="route.path"
        router
        background-color="#0f172a"
        text-color="#cbd5e1"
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
            effect="plain"
          >
            {{ role.role_name }}
          </el-tag>
          <span class="username">{{ userStore.userInfo?.username }}</span>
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
  background-color: #0f172a;
  display: flex;
  flex-direction: column;
}

.brand {
  height: 56px;
  padding: 0 20px;
  display: flex;
  align-items: baseline;
  gap: 8px;
  border-bottom: 1px solid #1e293b;
  color: #f8fafc;
}

.brand-title {
  font-size: 16px;
  font-weight: 600;
  line-height: 56px;
}

.brand-sub {
  font-size: 12px;
  color: #94a3b8;
}

.sidebar-menu {
  border-right: none;
  flex: 1;
}

.topbar {
  height: 56px;
  background-color: #ffffff;
  border-bottom: 1px solid #e5e7eb;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 24px;
}

.topbar-title {
  font-size: 16px;
  font-weight: 600;
  color: #1f2937;
}

.topbar-user {
  display: flex;
  align-items: center;
  gap: 10px;
}

.username {
  font-size: 14px;
  color: #374151;
}

.content {
  background-color: #f8fafc;
  padding: 20px;
  overflow-y: auto;
}
</style>
