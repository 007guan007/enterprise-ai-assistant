import { ElMessage } from 'element-plus'
import {
  createRouter,
  createWebHistory,
  type RouteRecordRaw,
} from 'vue-router'

import MainLayout from '@/layouts/MainLayout.vue'
import { useUserStore } from '@/stores/user'
import ApprovalView from '@/views/ApprovalView.vue'
import ChatView from '@/views/ChatView.vue'
import KnowledgeBaseView from '@/views/KnowledgeBaseView.vue'
import LoginView from '@/views/LoginView.vue'
import MyHrView from '@/views/MyHrView.vue'
import UserManageView from '@/views/UserManageView.vue'

// 扩展 Vue Router 的 meta 类型，让 to.meta.title / public / roles 有完整类型提示
declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    public?: boolean
    roles?: string[]
  }
}

const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: LoginView,
    meta: { title: '登录', public: true },
  },
  {
    path: '/',
    component: MainLayout,
    redirect: '/chat',
    children: [
      {
        path: 'chat',
        name: 'chat',
        component: ChatView,
        meta: { title: '智能助手' },
      },
      {
        path: 'knowledge-bases',
        name: 'knowledge-bases',
        component: KnowledgeBaseView,
        meta: { title: '知识库管理' },
      },
      {
        path: 'my-hr',
        name: 'my-hr',
        component: MyHrView,
        meta: { title: '我的业务' },
      },
      {
        path: 'approvals',
        name: 'approvals',
        component: ApprovalView,
        meta: { title: '审批管理', roles: ['SYSTEM_ADMIN', 'HR'] },
      },
      {
        path: 'users',
        name: 'users',
        component: UserManageView,
        meta: { title: '用户管理', roles: ['SYSTEM_ADMIN'] },
      },
    ],
  },
  // 未知路径兜底回主页，避免白屏
  {
    path: '/:pathMatch(.*)*',
    redirect: '/chat',
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 全局前置守卫：统一处理登录拦截、刷新恢复用户信息、角色访问校验
router.beforeEach(async (to) => {
  const userStore = useUserStore()

  // 1. 公开页（登录页）：已登录则直接进主页，未登录放行
  if (to.meta.public) {
    return userStore.isLoggedIn ? '/chat' : true
  }

  // 2. 受保护页但未登录：拦回登录页并记住原目标路径
  if (!userStore.isLoggedIn) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  // 3. 刚刷新页面：本地有 Token 但内存无用户信息，先补拉 /auth/me
  if (!userStore.userInfo) {
    try {
      await userStore.fetchUserInfo()
    } catch {
      userStore.logout()
      return { path: '/login', query: { redirect: to.fullPath } }
    }
  }

  // 4. 角色校验：防止无权限用户通过直接改地址栏访问管理页面
  const requiredRoles = to.meta.roles
  if (requiredRoles && requiredRoles.length > 0) {
    const allowed = requiredRoles.some((role) =>
      userStore.roleCodes.includes(role),
    )
    if (!allowed) {
      ElMessage.warning('无权限访问该页面')
      return '/chat'
    }
  }

  return true
})

export default router
