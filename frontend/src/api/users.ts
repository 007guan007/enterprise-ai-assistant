import type { RoleInfo } from '@/api/auth'
import request from '@/utils/request'

/** 用户实体，对齐后端 schemas/user.py::UserResponse */
export interface UserItem {
  id: number
  username: string
  status: 'active' | 'disabled' | string
  created_at: string
  roles: RoleInfo[]
}

/** 新增用户参数，对齐后端 schemas/user.py::UserCreate */
export interface UserCreatePayload {
  username: string
  password: string
  role_codes: string[]
}

/** 系统内置全部角色选项，对齐后端 init_data.sql 与 dependencies.py */
export const ROLE_OPTIONS = [
  { code: 'SYSTEM_ADMIN', label: '系统管理员' },
  { code: 'KNOWLEDGE_ADMIN', label: '知识库管理员' },
  { code: 'HR', label: '人事专员' },
  { code: 'EMPLOYEE', label: '普通员工' },
] as const

/** 查询全部用户列表（仅系统管理员） */
export function listUsersApi(): Promise<UserItem[]> {
  return request.get<UserItem[]>('/users')
}

/** 创建新用户（仅系统管理员） */
export function createUserApi(data: UserCreatePayload): Promise<UserItem> {
  return request.post<UserItem>('/users', data)
}

/** 启用或禁用用户（仅系统管理员） */
export function updateUserStatusApi(
  userId: number,
  status: 'active' | 'disabled',
): Promise<UserItem> {
  return request.patch<UserItem>(`/users/${userId}/status`, { status })
}

/** 整体替换用户角色（仅系统管理员） */
export function updateUserRolesApi(
  userId: number,
  roleCodes: string[],
): Promise<UserItem> {
  return request.put<UserItem>(`/users/${userId}/roles`, {
    role_codes: roleCodes,
  })
}
