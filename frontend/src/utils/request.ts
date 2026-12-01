import axios, { type AxiosError, type AxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'

// 本地存储 JWT 的统一键名，登录/登出/拦截器共用这一处定义
export const TOKEN_KEY = 'eaa_access_token'

interface ApiErrorPayload {
  detail?: string | Array<{ msg?: string }>
}

interface RequestClient {
  get<T = unknown>(url: string, config?: AxiosRequestConfig): Promise<T>
  post<T = unknown>(
    url: string,
    data?: unknown,
    config?: AxiosRequestConfig,
  ): Promise<T>
  put<T = unknown>(
    url: string,
    data?: unknown,
    config?: AxiosRequestConfig,
  ): Promise<T>
  patch<T = unknown>(
    url: string,
    data?: unknown,
    config?: AxiosRequestConfig,
  ): Promise<T>
  delete<T = unknown>(url: string, config?: AxiosRequestConfig): Promise<T>
}

const service = axios.create({
  // 相对路径：开发环境由 Vite 代理到 127.0.0.1:8000，生产环境由 Nginx 反代
  baseURL: '/api/v1',
  timeout: 30000,
})

// 请求拦截器：自动携带本地 JWT Token
service.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 从 FastAPI 异常响应中提取可读错误文案
function extractErrorMessage(error: AxiosError<ApiErrorPayload>): string {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string' && detail) {
    return detail
  }
  if (Array.isArray(detail) && detail[0]?.msg) {
    return detail[0].msg
  }
  return error.message || '请求失败，请稍后重试'
}

// 响应拦截器：成功直接解包 data，失败统一提示并处理 401
service.interceptors.response.use(
  (response) => response.data,
  (error: AxiosError<ApiErrorPayload>) => {
    const status = error.response?.status
    const requestUrl = error.config?.url ?? ''

    // 登录接口自身的 401 表示账号密码错误，只提示错误、不触发重定向
    if (status === 401 && !requestUrl.includes('/auth/login')) {
      localStorage.removeItem(TOKEN_KEY)
      ElMessage.error('登录已过期或账号已失效，请重新登录')
      // 直接跳转避免与 router / pinia 产生循环依赖
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
      return Promise.reject(error)
    }

    ElMessage.error(extractErrorMessage(error))
    return Promise.reject(error)
  },
)

export default service as unknown as RequestClient
