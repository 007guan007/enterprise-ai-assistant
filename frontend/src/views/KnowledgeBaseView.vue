<script setup lang="ts">
import {
  ChatLineRound,
  Delete,
  Edit,
  Plus,
  Refresh,
  Upload,
} from '@element-plus/icons-vue'
import {
  ElMessage,
  ElMessageBox,
  type FormInstance,
  type FormRules,
  type UploadRequestOptions,
} from 'element-plus'
import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue'

import type { SearchSourceItem } from '@/api/assistant'
import {
  chatKnowledgeBaseApi,
  createKnowledgeBaseApi,
  deleteDocumentApi,
  deleteKnowledgeBaseApi,
  listDocumentsApi,
  listKnowledgeBasesPageApi,
  processDocumentApi,
  updateKnowledgeBaseApi,
  uploadDocumentApi,
  type DocumentItem,
  type KnowledgeBaseChatResponse,
  type KnowledgeBaseFormPayload,
  type KnowledgeBaseItem,
} from '@/api/knowledgeBase'
import { useUserStore } from '@/stores/user'

const userStore = useUserStore()

const DOC_PAGE_SIZE = 20
const MAX_FILE_SIZE_MB = 20
const ALLOWED_EXTENSIONS = ['.pdf', '.txt', '.md']

// 左侧知识库列表状态
const knowledgeBases = ref<KnowledgeBaseItem[]>([])
const loadingKbs = ref(false)
const activeKbId = ref<number | null>(null)

const activeKb = computed(
  () =>
    knowledgeBases.value.find((item) => item.id === activeKbId.value) ?? null,
)

// 右侧文档表格与分页状态
const documents = ref<DocumentItem[]>([])
const docTotal = ref(0)
const docPage = ref(1)
const loadingDocs = ref(false)
const uploading = ref(false)
const processingDocId = ref<number | null>(null)

// 轮询定时器：有 pending / processing 文档时每 3 秒自动刷新进度
let pollTimer: ReturnType<typeof setInterval> | null = null

// 新建 / 编辑知识库弹窗状态
const kbDialogVisible = ref(false)
const editingKbId = ref<number | null>(null)
const savingKb = ref(false)
const kbFormRef = ref<FormInstance>()
const kbForm = reactive<KnowledgeBaseFormPayload>({
  name: '',
  description: '',
})
const kbRules: FormRules<KnowledgeBaseFormPayload> = {
  name: [
    { required: true, message: '请输入知识库名称', trigger: 'blur' },
    { max: 100, message: '名称不能超过 100 个字符', trigger: 'blur' },
  ],
}

// 右侧单库 RAG 问答测试抽屉状态
const testDrawerVisible = ref(false)
const testQuestion = ref('')
const testLoading = ref(false)
const testResult = ref<KnowledgeBaseChatResponse | null>(null)

const STATUS_META: Record<
  string,
  { label: string; type: 'info' | 'warning' | 'success' | 'danger' }
> = {
  pending: { label: '待处理', type: 'info' },
  processing: { label: '处理中', type: 'warning' },
  success: { label: '已入库', type: 'success' },
  failed: { label: '失败', type: 'danger' },
}

function getStatusMeta(status: string) {
  return STATUS_META[status] ?? { label: status, type: 'info' as const }
}

function formatDateTime(isoString: string): string {
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return ''
  return date.toLocaleString('zh-CN', { hour12: false })
}

function formatSourceTitle(source: SearchSourceItem): string {
  const parts: string[] = [source.filename || `文档 #${source.doc_id}`]
  if (source.page !== null) parts.push(`第 ${source.page} 页`)
  const headers = Object.values(source.headers || {}).filter(Boolean)
  if (headers.length > 0) parts.push(headers.join(' / '))
  return parts.join(' · ')
}

function stopPolling(): void {
  if (pollTimer !== null) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

/** 检测是否存在后台仍在解析的文档，决定开启或停止 3 秒轮询 */
function syncPolling(): void {
  const hasRunning = documents.value.some(
    (doc) => doc.status === 'pending' || doc.status === 'processing',
  )
  if (hasRunning && pollTimer === null) {
    pollTimer = setInterval(() => {
      void fetchDocuments(true)
    }, 3000)
  } else if (!hasRunning) {
    stopPolling()
  }
}

/** 加载全部知识库，并在需要时自动选中第一个 */
async function fetchKnowledgeBases(): Promise<void> {
  loadingKbs.value = true
  try {
    const res = await listKnowledgeBasesPageApi(0, 100)
    knowledgeBases.value = res.items

    // 若当前无选中库（或刚删除的库已不存在），默认切到第一个
    const exists = res.items.some((item) => item.id === activeKbId.value)
    if (!exists) {
      activeKbId.value = res.items[0]?.id ?? null
      docPage.value = 1
    }

    if (activeKbId.value !== null) {
      await fetchDocuments()
    } else {
      documents.value = []
      docTotal.value = 0
      stopPolling()
    }
  } finally {
    loadingKbs.value = false
  }
}

/** 加载当前选中知识库的文档列表（silent=true 时为后台轮询，不闪烁 loading 遮罩） */
async function fetchDocuments(silent = false): Promise<void> {
  if (activeKbId.value === null) return

  if (!silent) loadingDocs.value = true
  try {
    const skip = (docPage.value - 1) * DOC_PAGE_SIZE
    const res = await listDocumentsApi(activeKbId.value, skip, DOC_PAGE_SIZE)
    documents.value = res.items
    docTotal.value = res.total
    syncPolling()
  } finally {
    if (!silent) loadingDocs.value = false
  }
}

function handleSelectKb(kbId: number): void {
  if (activeKbId.value === kbId) return
  stopPolling()
  activeKbId.value = kbId
  docPage.value = 1
  void fetchDocuments()
}

function handlePageChange(page: number): void {
  docPage.value = page
  void fetchDocuments()
}

function openCreateKbDialog(): void {
  editingKbId.value = null
  kbForm.name = ''
  kbForm.description = ''
  kbDialogVisible.value = true
}

function openEditKbDialog(kb: KnowledgeBaseItem): void {
  editingKbId.value = kb.id
  kbForm.name = kb.name
  kbForm.description = kb.description ?? ''
  kbDialogVisible.value = true
}

async function handleSaveKb(): Promise<void> {
  if (!kbFormRef.value) return
  const valid = await kbFormRef.value.validate().catch(() => false)
  if (!valid) return

  savingKb.value = true
  try {
    const payload: KnowledgeBaseFormPayload = {
      name: kbForm.name.trim(),
      description: kbForm.description?.trim() || null,
    }
    if (editingKbId.value === null) {
      const created = await createKnowledgeBaseApi(payload)
      ElMessage.success('知识库创建成功')
      activeKbId.value = created.id
    } else {
      await updateKnowledgeBaseApi(editingKbId.value, payload)
      ElMessage.success('知识库更新成功')
    }
    kbDialogVisible.value = false
    await fetchKnowledgeBases()
  } finally {
    savingKb.value = false
  }
}

async function handleDeleteKb(kb: KnowledgeBaseItem): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除知识库「${kb.name}」吗？该库下的全部文档与向量数据将一并清除，不可恢复。`,
      '删除知识库',
      {
        type: 'warning',
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }

  await deleteKnowledgeBaseApi(kb.id)
  ElMessage.success('知识库已删除')
  await fetchKnowledgeBases()
}

/** 接管 el-upload 的自定义上传：前端预检扩展名和大小 → 走封装好的 Axios */
async function handleUpload(options: UploadRequestOptions): Promise<void> {
  if (activeKbId.value === null) return

  const rawFile = options.file
  const lowerName = rawFile.name.toLowerCase()
  const extAllowed = ALLOWED_EXTENSIONS.some((ext) => lowerName.endsWith(ext))
  if (!extAllowed) {
    ElMessage.warning('仅支持上传 PDF、TXT、Markdown (.md) 格式文件')
    return
  }
  if (rawFile.size === 0) {
    ElMessage.warning('不能上传空文件')
    return
  }
  if (rawFile.size > MAX_FILE_SIZE_MB * 1024 * 1024) {
    ElMessage.warning(`单个文件大小不能超过 ${MAX_FILE_SIZE_MB}MB`)
    return
  }

  uploading.value = true
  try {
    await uploadDocumentApi(activeKbId.value, rawFile)
    ElMessage.success('上传成功，正在后台解析与向量化...')
    docPage.value = 1
    await fetchDocuments()
  } finally {
    uploading.value = false
  }
}

async function handleProcessDoc(doc: DocumentItem): Promise<void> {
  processingDocId.value = doc.id
  try {
    await processDocumentApi(doc.id)
    ElMessage.success(`已提交「${doc.filename}」到后台重新解析与向量化...`)
    await fetchDocuments()
  } finally {
    processingDocId.value = null
  }
}

async function handleDeleteDoc(doc: DocumentItem): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `确定删除文档「${doc.filename}」吗？对应的向量索引也会同步清除。`,
      '删除文档',
      {
        type: 'warning',
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
      },
    )
  } catch {
    return
  }

  await deleteDocumentApi(doc.id)
  ElMessage.success('文档已删除')
  await fetchDocuments()
}

function openTestDrawer(): void {
  testQuestion.value = ''
  testResult.value = null
  testDrawerVisible.value = true
}

async function handleRunRagTest(): Promise<void> {
  if (activeKbId.value === null) return
  const q = testQuestion.value.trim()
  if (!q) {
    ElMessage.warning('请输入测试问题')
    return
  }

  testLoading.value = true
  try {
    testResult.value = await chatKnowledgeBaseApi(activeKbId.value, q, 5)
  } finally {
    testLoading.value = false
  }
}

onMounted(() => {
  void fetchKnowledgeBases()
})

onBeforeUnmount(() => {
  stopPolling()
})
</script>

<template>
  <div class="kb-page">
    <!-- 左侧：知识库列表 -->
    <aside class="kb-sidebar">
      <div class="kb-sidebar-header">
        <span class="sidebar-title">知识库列表</span>
        <el-button
          v-if="userStore.isKnowledgeAdmin"
          type="primary"
          size="small"
          :icon="Plus"
          @click="openCreateKbDialog"
        >
          新建
        </el-button>
      </div>

      <div v-loading="loadingKbs" class="kb-list">
        <el-empty
          v-if="!loadingKbs && knowledgeBases.length === 0"
          description="暂无知识库"
          :image-size="60"
        />

        <div
          v-for="kb in knowledgeBases"
          :key="kb.id"
          class="kb-item"
          :class="{ active: kb.id === activeKbId }"
          @click="handleSelectKb(kb.id)"
        >
          <div class="kb-item-main">
            <div class="kb-name">{{ kb.name }}</div>
            <div class="kb-desc">{{ kb.description || '暂无简介' }}</div>
          </div>

          <div
            v-if="userStore.isKnowledgeAdmin"
            class="kb-actions"
            @click.stop
          >
            <el-button
              link
              type="primary"
              size="small"
              :icon="Edit"
              @click="openEditKbDialog(kb)"
            />
            <el-button
              link
              type="danger"
              size="small"
              :icon="Delete"
              @click="handleDeleteKb(kb)"
            />
          </div>
        </div>
      </div>
    </aside>

    <!-- 右侧：当前知识库文档列表 -->
    <section class="kb-main">
      <template v-if="activeKb">
        <header class="kb-toolbar">
          <div>
            <h3 class="kb-current-title">{{ activeKb.name }}</h3>
            <p class="kb-current-desc">
              {{ activeKb.description || '支持 PDF / TXT / Markdown 文档解析与向量检索' }}
            </p>
          </div>

          <div class="kb-toolbar-actions">
            <el-upload
              v-if="userStore.isKnowledgeAdmin"
              :show-file-list="false"
              :http-request="handleUpload"
              accept=".pdf,.txt,.md"
            >
              <el-button type="primary" :icon="Upload" :loading="uploading">
                上传文档
              </el-button>
            </el-upload>

            <el-button :icon="ChatLineRound" @click="openTestDrawer">
              问答测试
            </el-button>

            <el-button :icon="Refresh" @click="fetchDocuments()">
              刷新
            </el-button>
          </div>
        </header>

        <div class="doc-table-wrap">
          <el-table
            v-loading="loadingDocs"
            :data="documents"
            stripe
            style="width: 100%"
            empty-text="该知识库暂无文档，请先上传 PDF / TXT / Markdown 文件"
          >
            <el-table-column prop="filename" label="文件名" min-width="220" />
            <el-table-column prop="file_type" label="格式" width="90">
              <template #default="{ row }">
                <el-tag size="small" effect="plain">
                  {{ row.file_type.toUpperCase() }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="status" label="处理状态" width="110">
              <template #default="{ row }">
                <el-tooltip
                  v-if="row.status === 'failed' && row.error_message"
                  :content="row.error_message"
                  placement="top"
                  :show-after="150"
                >
                  <el-tag
                    :type="getStatusMeta(row.status).type"
                    size="small"
                    style="cursor: help"
                  >
                    {{ getStatusMeta(row.status).label }}
                  </el-tag>
                </el-tooltip>
                <el-tag
                  v-else
                  :type="getStatusMeta(row.status).type"
                  size="small"
                >
                  {{ getStatusMeta(row.status).label }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="chunk_count" label="切分块数" width="100" />
            <el-table-column label="上传时间" width="180">
              <template #default="{ row }">
                {{ formatDateTime(row.created_at) }}
              </template>
            </el-table-column>
            <el-table-column
              v-if="userStore.isKnowledgeAdmin"
              label="操作"
              width="160"
              fixed="right"
            >
              <template #default="{ row }">
                <el-button
                  link
                  type="primary"
                  size="small"
                  :loading="processingDocId === row.id"
                  @click="handleProcessDoc(row)"
                >
                  重新处理
                </el-button>
                <el-button
                  link
                  type="danger"
                  size="small"
                  @click="handleDeleteDoc(row)"
                >
                  删除
                </el-button>
              </template>
            </el-table-column>
          </el-table>

          <div v-if="docTotal > DOC_PAGE_SIZE" class="pagination-wrap">
            <el-pagination
              v-model:current-page="docPage"
              :page-size="DOC_PAGE_SIZE"
              :total="docTotal"
              layout="total, prev, pager, next"
              @current-change="handlePageChange"
            />
          </div>
        </div>
      </template>

      <div v-else class="kb-empty">
        <el-empty description="请先在左侧选择或创建一个知识库" />
      </div>
    </section>

    <!-- 弹窗：新建 / 编辑知识库 -->
    <el-dialog
      v-model="kbDialogVisible"
      :title="editingKbId === null ? '新建知识库' : '编辑知识库'"
      width="460px"
    >
      <el-form
        ref="kbFormRef"
        :model="kbForm"
        :rules="kbRules"
        label-width="88px"
      >
        <el-form-item label="名称" prop="name">
          <el-input
            v-model="kbForm.name"
            placeholder="例如：企业员工制度手册"
            maxlength="100"
            show-word-limit
          />
        </el-form-item>
        <el-form-item label="简介" prop="description">
          <el-input
            v-model="kbForm.description"
            type="textarea"
            :rows="3"
            placeholder="选填：说明该知识库存放哪些资料"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="kbDialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="savingKb" @click="handleSaveKb">
          保存
        </el-button>
      </template>
    </el-dialog>

    <!-- 抽屉：单库无状态 RAG 问答测试 -->
    <el-drawer
      v-model="testDrawerVisible"
      :title="`知识库问答测试 · ${activeKb?.name ?? ''}`"
      size="500px"
    >
      <div class="rag-test-body">
        <el-alert
          type="info"
          :closable="false"
          title="单轮无状态 RAG 测试，直接验证当前知识库的检索与回答效果，不写入聊天历史。"
          style="margin-bottom: 16px"
        />

        <div class="rag-test-input">
          <el-input
            v-model="testQuestion"
            type="textarea"
            :rows="3"
            placeholder="输入测试问题，例如：年假申请需要提前几天？"
          />
          <el-button
            type="primary"
            :loading="testLoading"
            style="margin-top: 10px; width: 100%"
            @click="handleRunRagTest"
          >
            开始检索并回答
          </el-button>
        </div>

        <div v-if="testResult" class="rag-test-result">
          <div class="result-section-title">模型回答</div>
          <div class="result-answer">{{ testResult.answer }}</div>

          <div class="result-section-title">
            命中参考片段（{{ testResult.sources.length }} 条）
          </div>
          <el-empty
            v-if="testResult.sources.length === 0"
            description="未检索到相关文档片段"
            :image-size="56"
          />
          <div
            v-for="(src, idx) in testResult.sources"
            :key="`${src.doc_id}-${idx}`"
            class="test-source-card"
          >
            <div class="test-source-header">
              <span>[{{ idx + 1 }}] {{ formatSourceTitle(src) }}</span>
              <el-tag size="small" type="success" effect="plain">
                相似度 {{ src.score.toFixed(3) }}
              </el-tag>
            </div>
            <div class="test-source-text">{{ src.text }}</div>
          </div>
        </div>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.kb-page {
  display: flex;
  height: calc(100vh - 100px);
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
  box-shadow: 0 4px 20px rgba(15, 23, 42, 0.04);
  overflow: hidden;
}

.kb-sidebar {
  width: 280px;
  border-right: 1px solid #e5e7eb;
  background: #f8fafc;
  display: flex;
  flex-direction: column;
}

.kb-sidebar-header {
  height: 56px;
  padding: 0 16px;
  border-bottom: 1px solid #e5e7eb;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.sidebar-title {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
}

.kb-list {
  flex: 1;
  overflow-y: auto;
  padding: 10px;
}

.kb-item {
  padding: 12px;
  border-radius: 10px;
  cursor: pointer;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 6px;
  border: 1px solid transparent;
  transition: all 0.16s ease;
}

.kb-item:hover {
  background: #eef2f7;
}

.kb-item.active {
  background: #eff6ff;
  border-color: #bfdbfe;
}

.kb-item-main {
  min-width: 0;
  flex: 1;
}

.kb-name {
  font-size: 14px;
  font-weight: 600;
  color: #1e293b;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kb-desc {
  margin-top: 4px;
  font-size: 12px;
  color: #64748b;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kb-actions {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.kb-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.kb-toolbar {
  padding: 16px 24px;
  border-bottom: 1px solid #e5e7eb;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.kb-current-title {
  margin: 0 0 4px;
  font-size: 16px;
  color: #1f2937;
}

.kb-current-desc {
  margin: 0;
  font-size: 12px;
  color: #6b7280;
}

.kb-toolbar-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.doc-table-wrap {
  flex: 1;
  overflow-y: auto;
  padding: 16px 24px;
}

.pagination-wrap {
  margin-top: 16px;
  display: flex;
  justify-content: flex-end;
}

.kb-empty {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}

.rag-test-result {
  margin-top: 20px;
}

.result-section-title {
  font-size: 13px;
  font-weight: 600;
  color: #334155;
  margin: 16px 0 8px;
}

.result-answer {
  padding: 12px 14px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  font-size: 14px;
  line-height: 1.65;
  white-space: pre-wrap;
  color: #1f2937;
}

.test-source-card {
  padding: 10px 12px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  margin-bottom: 10px;
}

.test-source-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  font-weight: 600;
  color: #334155;
  margin-bottom: 6px;
}

.test-source-text {
  font-size: 12px;
  color: #475569;
  line-height: 1.55;
  white-space: pre-wrap;
}
</style>
