import type { SearchSourceItem } from '@/api/assistant'
import request from '@/utils/request'

/** 知识库实体，对齐后端 schemas/knowledge_base.py::KnowledgeBaseResponse */
export interface KnowledgeBaseItem {
  id: number
  name: string
  description: string | null
  created_by: number
  created_at: string
}

export interface KnowledgeBasePageResponse {
  total: number
  items: KnowledgeBaseItem[]
}

export interface KnowledgeBaseFormPayload {
  name: string
  description?: string | null
}

/** 文档实体，对齐后端 schemas/document.py::DocumentResponse */
export interface DocumentItem {
  id: number
  knowledge_base_id: number
  filename: string
  file_type: string
  status: 'pending' | 'processing' | 'success' | 'failed' | string
  chunk_count: number
  error_message?: string | null
  created_at: string
}

export interface DocumentListResponse {
  total: number
  items: DocumentItem[]
}

/** 单库无状态 RAG 问答响应，对齐后端 schemas/chat.py::ChatResponse */
export interface KnowledgeBaseChatResponse {
  question: string
  answer: string
  sources: SearchSourceItem[]
}

/** 分页查询知识库列表 */
export function listKnowledgeBasesPageApi(
  skip = 0,
  limit = 100,
): Promise<KnowledgeBasePageResponse> {
  return request.get<KnowledgeBasePageResponse>('/knowledge-bases', {
    params: { skip, limit },
  })
}

/** 创建知识库（知识库管理员 / 系统管理员） */
export function createKnowledgeBaseApi(
  data: KnowledgeBaseFormPayload,
): Promise<KnowledgeBaseItem> {
  return request.post<KnowledgeBaseItem>('/knowledge-bases', data)
}

/** 更新知识库（知识库管理员 / 系统管理员） */
export function updateKnowledgeBaseApi(
  kbId: number,
  data: KnowledgeBaseFormPayload,
): Promise<KnowledgeBaseItem> {
  return request.put<KnowledgeBaseItem>(`/knowledge-bases/${kbId}`, data)
}

/** 删除知识库（知识库管理员 / 系统管理员） */
export function deleteKnowledgeBaseApi(kbId: number): Promise<void> {
  return request.delete<void>(`/knowledge-bases/${kbId}`)
}

/** 分页查询指定知识库下的文档列表 */
export function listDocumentsApi(
  kbId: number,
  skip = 0,
  limit = 20,
): Promise<DocumentListResponse> {
  return request.get<DocumentListResponse>(
    `/knowledge-bases/${kbId}/documents`,
    {
      params: { skip, limit },
    },
  )
}

/** 上传文档（FormData 自动生成 multipart boundary，切勿手写 Content-Type） */
export function uploadDocumentApi(
  kbId: number,
  file: File,
): Promise<DocumentItem> {
  const formData = new FormData()
  // 字段名 'file' 与后端 documents.py 的 file: UploadFile 参数严格一致
  formData.append('file', file)
  return request.post<DocumentItem>(
    `/knowledge-bases/${kbId}/documents`,
    formData,
  )
}

/** 手动触发或重试文档解析入库 */
export function processDocumentApi(documentId: number): Promise<DocumentItem> {
  return request.post<DocumentItem>(`/documents/${documentId}/process`)
}

/** 删除文档（后端按「向量 → 记录 → 文件」顺序清理） */
export function deleteDocumentApi(documentId: number): Promise<void> {
  return request.delete<void>(`/documents/${documentId}`)
}

/** 单库无状态 RAG 问答测试（不创建历史会话） */
export function chatKnowledgeBaseApi(
  kbId: number,
  question: string,
  topK = 5,
): Promise<KnowledgeBaseChatResponse> {
  return request.post<KnowledgeBaseChatResponse>(
    `/knowledge-bases/${kbId}/chat`,
    {
      question,
      top_k: topK,
    },
  )
}
