import request, { TOKEN_KEY } from '@/utils/request'

/** 历史会话概要，对齐后端 schemas/conversation.py::ConversationResponse */
export interface ConversationItem {
  id: number
  title: string | null
  created_at: string
  updated_at: string
}

/** 历史会话分页列表 */
export interface ConversationListResponse {
  total: number
  items: ConversationItem[]
}

/** 单条历史消息 */
export interface ChatMessageItem {
  role: 'user' | 'assistant'
  content: string
  created_at: string
}

/** 会话详情（含全部历史消息） */
export interface ConversationDetailResponse extends ConversationItem {
  messages: ChatMessageItem[]
}

/** 知识库下拉选项，对齐后端 schemas/knowledge_base.py::KnowledgeBaseResponse */
export interface KnowledgeBaseOption {
  id: number
  name: string
  description: string | null
}

export interface KnowledgeBaseListResponse {
  total: number
  items: KnowledgeBaseOption[]
}

/** 知识库引用出处，对齐后端 schemas/search.py::SearchResultItem */
export interface SearchSourceItem {
  text: string
  score: number
  doc_id: number
  filename: string | null
  page: number | null
  headers: Record<string, string>
}

/** 流式对话请求体，对齐后端 schemas/agent.py::AssistantChatRequest */
export interface AssistantStreamRequest {
  message: string
  knowledge_base_id?: number | null
  conversation_id?: number | null
}

/** 人工确认（HITL）恢复请求体，对齐后端 schemas/agent.py::AssistantResumeRequest */
export interface AssistantResumeRequest {
  thread_id: string
  approved: boolean
  message: string
  conversation_id?: number | null
}

/** 写操作人工确认卡片载荷（由后端 event: interrupt 下发） */
export interface InterruptPayload {
  thread_id: string
  conversation_id?: number | null
  action: string
  title: string
  summary: string
  payload: {
    leave_type?: string
    leave_type_label?: string
    start_date?: string
    end_date?: string
    days?: number
    reason?: string | null
  }
}

/** SSE 各事件回调集合，由页面层按需订阅 */
export interface StreamCallbacks {
  onIntent?: (intent: string) => void
  onStatus?: (stage: string) => void
  onToken?: (content: string) => void
  onInterrupt?: (interrupt: InterruptPayload) => void
  onSources?: (sources: SearchSourceItem[]) => void
  onDone?: (conversationId: number) => void
  onError?: (message: string) => void
}

/** 分页查询历史会话（最近活跃在前） */
export function listConversationsApi(
  skip = 0,
  limit = 20,
): Promise<ConversationListResponse> {
  return request.get<ConversationListResponse>('/conversations', {
    params: { skip, limit },
  })
}

/** 查询单个会话详情及全部消息 */
export function getConversationDetailApi(
  conversationId: number,
): Promise<ConversationDetailResponse> {
  return request.get<ConversationDetailResponse>(
    `/conversations/${conversationId}`,
  )
}

/** 查询知识库列表，供助手顶部选择关联知识库 */
export function listKnowledgeBasesApi(
  limit = 100,
): Promise<KnowledgeBaseListResponse> {
  return request.get<KnowledgeBaseListResponse>('/knowledge-bases', {
    params: { skip: 0, limit },
  })
}

/** 解析单帧 SSE 文本并分发到对应回调 */
function dispatchSseFrame(frame: string, callbacks: StreamCallbacks): void {
  let eventName = ''
  const dataLines: string[] = []

  for (const line of frame.split('\n')) {
    if (line.startsWith('event:')) {
      eventName = line.slice('event:'.length).trim()
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice('data:'.length).trim())
    }
  }

  if (!eventName || dataLines.length === 0) return

  const payload = JSON.parse(dataLines.join('\n')) as Record<string, unknown>

  switch (eventName) {
    case 'intent':
      if (typeof payload.intent === 'string') {
        callbacks.onIntent?.(payload.intent)
      }
      break
    case 'status':
      if (typeof payload.stage === 'string') {
        callbacks.onStatus?.(payload.stage)
      }
      break
    case 'token':
      if (typeof payload.content === 'string') {
        callbacks.onToken?.(payload.content)
      }
      break
    case 'interrupt':
      if (typeof payload.thread_id === 'string') {
        callbacks.onInterrupt?.(payload as unknown as InterruptPayload)
      }
      break
    case 'sources':
      if (Array.isArray(payload.sources)) {
        callbacks.onSources?.(payload.sources as SearchSourceItem[])
      }
      break
    case 'done':
      if (typeof payload.conversation_id === 'number') {
        callbacks.onDone?.(payload.conversation_id)
      }
      break
    case 'error':
      callbacks.onError?.(
        typeof payload.message === 'string'
          ? payload.message
          : '生成回答失败，请稍后重试',
      )
      break
  }
}

/** 公共 POST SSE 流式消费器：统一处理 JWT 携带、开流前 401/错误拦截、中文防乱码解码与按帧分发 */
async function consumeSseStream(
  url: string,
  payload: unknown,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const token = localStorage.getItem(TOKEN_KEY)
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`
  }

  const response = await fetch(url, {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
    signal,
  })

  // 开流前 HTTP 错误处理（fetch 不会对 4xx/5xx 自动抛错）
  if (!response.ok) {
    if (response.status === 401) {
      localStorage.removeItem(TOKEN_KEY)
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
      throw new Error('登录已过期，请重新登录')
    }

    let detail = `请求失败 (${response.status})`
    try {
      const errJson = (await response.json()) as { detail?: string }
      if (typeof errJson.detail === 'string' && errJson.detail) {
        detail = errJson.detail
      }
    } catch {
      // 响应非 JSON（如 502）时保留默认状态码提示
    }
    throw new Error(detail)
  }

  if (!response.body) {
    throw new Error('当前浏览器不支持流式响应读取')
  }

  const reader = response.body.getReader()
  // stream: true 避免多字节中文字符跨块传输时被截断乱码
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
    const frames = buffer.split('\n\n')
    // 最后一段可能还未接收完整，留在缓冲区等下一块拼接
    buffer = frames.pop() ?? ''

    for (const frame of frames) {
      if (frame.trim()) {
        dispatchSseFrame(frame, callbacks)
      }
    }
  }

  // 刷出解码器残余字节并处理最后一帧
  buffer += decoder.decode().replace(/\r\n/g, '\n')
  if (buffer.trim()) {
    dispatchSseFrame(buffer, callbacks)
  }
}

/** 消费 POST /api/v1/assistant/chat/stream 发起流式对话 */
export function streamAssistantChat(
  payload: AssistantStreamRequest,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  return consumeSseStream(
    '/api/v1/assistant/chat/stream',
    payload,
    callbacks,
    signal,
  )
}

/** 消费 POST /api/v1/assistant/chat/resume 在人工确认后恢复挂起流 */
export function resumeAssistantChat(
  payload: AssistantResumeRequest,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
): Promise<void> {
  return consumeSseStream(
    '/api/v1/assistant/chat/resume',
    payload,
    callbacks,
    signal,
  )
}
