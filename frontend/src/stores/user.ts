import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import {
  getMeApi,
  loginApi,
  type CurrentUser,
  type LoginRequest,
} from '@/api/auth'
import { TOKEN_KEY } from '@/utils/request'

/** 用户登录态与角色权限仓库（Setup Store 写法） */
export const useUserStore = defineStore('user', () => {
  // 初始化时从 localStorage 恢复 Token，保证刷新页面后登录态不丢失
  const token = ref<string>(localStorage.getItem(TOKEN_KEY) ?? '')
  // 当前登录用户信息（未登录或刚刷新尚未拉取 /auth/me 时为 null）
  const userInfo = ref<CurrentUser | null>(null)

  const isLoggedIn = computed(() => Boolean(token.value))

  // 提取当前用户的全部角色编码，供下面三个权限计算属性复用
  const roleCodes = computed(
    () => userInfo.value?.roles.map((item) => item.role_code) ?? [],
  )

  // 对齐后端 dependencies.py 的角色划分（前端仅控制菜单/按钮显隐，真正鉴权在后端）
  const isSystemAdmin = computed(() => roleCodes.value.includes('SYSTEM_ADMIN'))
  const isKnowledgeAdmin = computed(
    () =>
      roleCodes.value.includes('SYSTEM_ADMIN') ||
      roleCodes.value.includes('KNOWLEDGE_ADMIN'),
  )
  const isHrOrAdmin = computed(
    () =>
      roleCodes.value.includes('SYSTEM_ADMIN') ||
      roleCodes.value.includes('HR'),
  )

  /** 拉取当前用户信息与角色 */
  async function fetchUserInfo(): Promise<void> {
    userInfo.value = await getMeApi()
  }

  /** 执行登录：换取 Token、持久化到本地，并立刻拉取用户信息 */
  async function login(form: LoginRequest): Promise<void> {
    const res = await loginApi(form)
    token.value = res.access_token
    localStorage.setItem(TOKEN_KEY, res.access_token)
    await fetchUserInfo()
  }

  /** 退出登录：清空内存状态与本地持久化 Token */
  function logout(): void {
    token.value = ''
    userInfo.value = null
    localStorage.removeItem(TOKEN_KEY)
  }

  return {
    token,
    userInfo,
    isLoggedIn,
    roleCodes,
    isSystemAdmin,
    isKnowledgeAdmin,
    isHrOrAdmin,
    fetchUserInfo,
    login,
    logout,
  }
})
