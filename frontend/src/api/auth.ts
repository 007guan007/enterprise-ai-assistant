import request from '@/utils/request'

/** 登录请求参数，对齐后端 schemas/auth.py::LoginRequest */
export interface LoginRequest {
  username: string
  password: string
}

/** 登录响应，对齐后端 schemas/auth.py::TokenResponse */
export interface TokenResponse {
  access_token: string
  token_type: string
}

/** 角色信息，对齐后端 schemas/auth.py::RoleInfo */
export interface RoleInfo {
  role_name: string
  role_code: string
}

/** 当前登录用户信息，对齐后端 schemas/auth.py::CurrentUserResponse */
export interface CurrentUser {
  id: number
  username: string
  status: string
  roles: RoleInfo[]
}

/** 用户名密码登录，返回 JWT Token */
export function loginApi(data: LoginRequest): Promise<TokenResponse> {
  return request.post<TokenResponse>('/auth/login', data)
}

/** 获取当前登录用户信息及角色列表 */
export function getMeApi(): Promise<CurrentUser> {
  return request.get<CurrentUser>('/auth/me')
}
