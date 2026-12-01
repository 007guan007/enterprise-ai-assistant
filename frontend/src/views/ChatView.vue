<script setup lang="ts">
import {
  ChatDotSquare,
  Plus,
  Position,
  VideoPause,
} from '@element-plus/icons-vue'
import { ElMessage } from 'element-plus'
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'

import {
  getConversationDetailApi,
  listConversationsApi,
  listKnowledgeBasesApi,
  streamAssistantChat,
  type ConversationItem,
  type KnowledgeBaseOption,
  type SearchSourceItem,
} from '@/api/assistant'

/** 前端展示用的消息模型：在后端 role/content 基础上扩展流式状态与引用来源 */
interface DisplayMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  statusText?: string
  sources?: SearchSourceItem[]
  streaming?: boolean
}

const PAGE_SIZE = 20

// 意图标识 → 中文提示，收到 intent 事件后第一时间给用户反馈
const INTENT_LABELS: Record<string, string> = {
  knowledge: '正在检索企业知识库...',
  business: '正在查询个人业务数据...',
  chat: '正在思考回答...',
}

// 欢迎页快捷提问示例
const QUICK_PROMPTS = [
  '帮我查一下我今年还剩多少天年假？',
  '查询我最近的请假记录和报销进度',
  '公司请假与年假申请有什么规定？',
]

// 左侧历史会话列表状态
const conversations = ref<ConversationItem[]>([])
const totalConversations = ref(0)
const loadingHistory = ref(false)
const loadingMore = ref(false)
const currentConversationId = ref<number | null>(null)

// 顶部关联知识库下拉状态
const knowledgeBases = ref<KnowledgeBaseOption[]>([])
const selectedKbId = ref<number | null>(null)

// 右侧消息列表与发送状态
const messages = ref<DisplayMessage[]>([])
const loadingMessages = ref(false)
const inputText = ref('')
const sending = ref(false)
const messageListRef = ref<HTMLElement>()

// 控制主动中断正在进行的 SSE 流
let abortController: AbortController | null = null

function createMessageId(): string {
  return `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
}

/** 平滑滚动消息区到底部 */
async function scrollToBottom(): Promise<void> {
  await nextTick()
  if (messageListRef.value) {
    messageListRef.value.scrollTop = messageListRef.value.scrollHeight
  }
}

/** 格式化会话更新时间（简洁展示月-日 时:分） */
function formatTime(isoString: string): string {
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return ''
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  const hours = String(date.getHours()).padStart(2, '0')
  const minutes = String(date.getMinutes()).padStart(2, '0')
  return `${month}-${day} ${hours}:${minutes}`
}

/** 拼装单条引用来源标题（文件名 > 页码 > 标题层级） */
function formatSourceTitle(source: SearchSourceItem): string {
  const parts: string[] = [source.filename || `文档 #${source.doc_id}`]
  if (source.page !== null) {
    parts.push(`第 ${source.page} 页`)
  }
  const headerText = Object.values(source.headers || {}).filter(Boolean)
  if (headerText.length > 0) {
    parts.push(headerText.join(' / '))
  }
  return parts.join(' · ')
}

/** 拉取历史会话第 1 页（覆盖列表，保证最新活跃会话排在最上面） */
async function refreshConversations(): Promise<void> {
  loadingHistory.value = true
  try {
    const res = await listConversationsApi(0, PAGE_SIZE)
    conversations.value = res.items
    totalConversations.value = res.total
  } finally {
    loadingHistory.value = false
  }
}

/** 点击「加载更多」：把当前已加载条数作为 skip，追加下一页到列表末尾 */
async function loadMoreConversations(): Promise<void> {
  loadingMore.value = true
  try {
    const res = await listConversationsApi(
      conversations.value.length,
      PAGE_SIZE,
    )
    conversations.value.push(...res.items)
    totalConversations.value = res.total
  } finally {
    loadingMore.value = false
  }
}

/** 页面初始化：并行加载历史会话第 1 页与可选知识库列表 */
async function initPage(): Promise<void> {
  loadingHistory.value = true
  try {
    const [convRes, kbRes] = await Promise.all([
      listConversationsApi(0, PAGE_SIZE),
      listKnowledgeBasesApi(100),
    ])
    conversations.value = convRes.items
    totalConversations.value = convRes.total
    knowledgeBases.value = kbRes.items
  } finally {
    loadingHistory.value = false
  }
}

/** 点击左侧「+ 新建对话」：清空当前会话与消息，回到欢迎态 */
function handleNewChat(): void {
  if (sending.value) {
    ElMessage.warning('请先等待当前回答结束或点击停止')
    return
  }
  currentConversationId.value = null
  messages.value = []
}

/** 点击左侧某条历史会话：拉取该会话完整消息并回放到右侧 */
async function handleSelectConversation(id: number): Promise<void> {
  if (sending.value) {
    ElMessage.warning('请先等待当前回答结束或点击停止')
    return
  }
  if (currentConversationId.value === id) return

  currentConversationId.value = id
  loadingMessages.value = true
  try {
    const detail = await getConversationDetailApi(id)
    messages.value = detail.messages.map((item, idx) => ({
      id: `${detail.id}-${idx}`,
      role: item.role,
      content: item.content,
    }))
    await scrollToBottom()
  } finally {
    loadingMessages.value = false
  }
}

/** 主动中断当前流式回答 */
function handleStop(): void {
  abortController?.abort()
}

/** 发送消息并消费 SSE 流式响应 */
async function handleSend(presetText?: string): Promise<void> {
  const text = (presetText ?? inputText.value).trim()
  if (!text || sending.value) return

  inputText.value = ''
  sending.value = true

  // 先在右侧插入用户消息与一条空的助手占位气泡，立刻给用户视觉反馈
  messages.value.push({
    id: createMessageId(),
    role: 'user',
    content: text,
  })

  const assistantMsg: DisplayMessage = {
    id: createMessageId(),
    role: 'assistant',
    content: '',
    statusText: '正在连接智能助手...',
    sources: [],
    streaming: true,
  }
  messages.value.push(assistantMsg)
  // 从响应式数组取回代理对象，后续修改属性才会触发 Vue 实时刷新打字机效果
  const activeMsg = messages.value[messages.value.length - 1]!
  await scrollToBottom()

  abortController = new AbortController()
  let receivedError = false

  try {
    await streamAssistantChat(
      {
        message: text,
        conversation_id: currentConversationId.value,
        knowledge_base_id: selectedKbId.value,
      },
      {
        onIntent(intent) {
          activeMsg.statusText = INTENT_LABELS[intent] ?? '正在处理中...'
        },
        onStatus() {
          activeMsg.statusText = '正在调用工具查询数据...'
        },
        onToken(content) {
          activeMsg.statusText = ''
          activeMsg.content += content
          void scrollToBottom()
        },
        onSources(sources) {
          activeMsg.sources = sources
          void scrollToBottom()
        },
        onDone(conversationId) {
          currentConversationId.value = conversationId
          activeMsg.statusText = ''
          activeMsg.streaming = false
          // 本轮已成功落库，刷新左侧列表让最新会话置顶
          void refreshConversations()
        },
        onError(message) {
          receivedError = true
          ElMessage.error(message)
        },
      },
      abortController.signal,
    )
  } catch (err) {
    // 主动点停止触发的 AbortError 不按异常报错处理
    if (err instanceof DOMException && err.name === 'AbortError') {
      activeMsg.statusText = ''
      if (!activeMsg.content) {
        activeMsg.content = '（已停止生成）'
      }
    } else {
      receivedError = true
      const msg = err instanceof Error ? err.message : '请求失败，请稍后重试'
      ElMessage.error(msg)
    }
  } finally {
    activeMsg.streaming = false
    activeMsg.statusText = ''
    sending.value = false
    abortController = null

    // 如果中途出错且未吐出任何内容，移除空占位并把问题还原回输入框方便重试
    if (receivedError && !activeMsg.content) {
      messages.value.pop()
      messages.value.pop()
      inputText.value = text
    }
  }
}

/** 输入框快捷键：Enter 发送，Shift+Enter 换行 */
function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    void handleSend()
  }
}

onMounted(() => {
  void initPage()
})

// 离开页面时自动断开未结束的 SSE 流，避免内存与连接泄漏
onBeforeUnmount(() => {
  abortController?.abort()
})
</script>

<template>
  <div class="chat-page">
    <!-- 左侧：历史会话栏 -->
    <aside class="history-panel">
      <div class="history-header">
        <el-button
          type="primary"
          class="new-chat-btn"
          :icon="Plus"
          @click="handleNewChat"
        >
          新建对话
        </el-button>
      </div>

      <div v-loading="loadingHistory" class="history-list">
        <el-empty
          v-if="!loadingHistory && conversations.length === 0"
          description="暂无历史对话"
          :image-size="64"
        />

        <div
          v-for="item in conversations"
          :key="item.id"
          class="history-item"
          :class="{ active: item.id === currentConversationId }"
          @click="handleSelectConversation(item.id)"
        >
          <div class="history-title">
            {{ item.title || `会话 #${item.id}` }}
          </div>
          <div class="history-time">{{ formatTime(item.updated_at) }}</div>
        </div>

        <div
          v-if="conversations.length < totalConversations"
          class="load-more-wrap"
        >
          <el-button
            text
            size="small"
            :loading="loadingMore"
            @click="loadMoreConversations"
          >
            加载更多（{{ conversations.length }}/{{ totalConversations }}）
          </el-button>
        </div>
      </div>
    </aside>

    <!-- 右侧：主对话区 -->
    <section class="chat-main">
      <!-- 顶部工具条：选择关联知识库 -->
      <header class="chat-toolbar">
        <div class="toolbar-left">
          <span class="toolbar-label">关联知识库：</span>
          <el-select
            v-model="selectedKbId"
            placeholder="不关联（仅业务查询与日常对话）"
            clearable
            style="width: 280px"
            :disabled="sending"
          >
            <el-option
              v-for="kb in knowledgeBases"
              :key="kb.id"
              :label="kb.name"
              :value="kb.id"
            />
          </el-select>
        </div>
        <span class="toolbar-tip">
          支持同时查询个人年假 / 请假 / 报销与企业制度
        </span>
      </header>

      <!-- 中间消息展示区 -->
      <div
        ref="messageListRef"
        v-loading="loadingMessages"
        class="message-list"
      >
        <!-- 空对话欢迎引导 -->
        <div v-if="messages.length === 0 && !loadingMessages" class="welcome">
          <el-icon :size="40" color="#3b82f6"><ChatDotSquare /></el-icon>
          <h2>你好，我是企业智能助手</h2>
          <p>
            可以直接询问公司制度流程（需在上方选择知识库），或查询本人的年假余额、请假与报销进度。
          </p>
          <div class="quick-prompts">
            <el-button
              v-for="prompt in QUICK_PROMPTS"
              :key="prompt"
              plain
              round
              @click="handleSend(prompt)"
            >
              {{ prompt }}
            </el-button>
          </div>
        </div>

        <!-- 气泡消息列表 -->
        <div
          v-for="msg in messages"
          :key="msg.id"
          class="message-row"
          :class="msg.role"
        >
          <div class="bubble">
            <div v-if="msg.statusText" class="status-hint">
              {{ msg.statusText }}
            </div>

            <div class="bubble-content">
              {{ msg.content }}<span v-if="msg.streaming" class="cursor">▍</span>
            </div>

            <!-- 知识库引用出处（有来源时才展示） -->
            <el-collapse
              v-if="msg.sources && msg.sources.length > 0"
              class="sources-collapse"
            >
              <el-collapse-item :title="`参考来源（${msg.sources.length} 条）`">
                <div
                  v-for="(src, index) in msg.sources"
                  :key="`${src.doc_id}-${index}`"
                  class="source-item"
                >
                  <div class="source-meta">
                    [{{ index + 1 }}] {{ formatSourceTitle(src) }}
                  </div>
                  <div class="source-text">{{ src.text }}</div>
                </div>
              </el-collapse-item>
            </el-collapse>
          </div>
        </div>
      </div>

      <!-- 底部输入栏 -->
      <footer class="chat-input-bar">
        <el-input
          v-model="inputText"
          type="textarea"
          :rows="2"
          resize="none"
          placeholder="输入问题，按 Enter 发送，Shift + Enter 换行..."
          :disabled="sending"
          @keydown="handleKeydown"
        />
        <div class="input-actions">
          <el-button
            v-if="sending"
            type="warning"
            :icon="VideoPause"
            @click="handleStop"
          >
            停止
          </el-button>
          <el-button
            v-else
            type="primary"
            :icon="Position"
            :disabled="!inputText.trim()"
            @click="handleSend()"
          >
            发送
          </el-button>
        </div>
      </footer>
    </section>
  </div>
</template>

<style scoped>
.chat-page {
  display: flex;
  height: calc(100vh - 96px);
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  overflow: hidden;
}

.history-panel {
  width: 260px;
  border-right: 1px solid #e5e7eb;
  display: flex;
  flex-direction: column;
  background: #f8fafc;
}

.history-header {
  padding: 14px;
  border-bottom: 1px solid #e5e7eb;
}

.new-chat-btn {
  width: 100%;
}

.history-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.history-item {
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  margin-bottom: 4px;
  transition: background-color 0.15s;
}

.history-item:hover {
  background-color: #e2e8f0;
}

.history-item.active {
  background-color: #dbeafe;
  color: #1d4ed8;
}

.history-title {
  font-size: 13px;
  font-weight: 500;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.history-time {
  margin-top: 4px;
  font-size: 11px;
  color: #64748b;
}

.load-more-wrap {
  text-align: center;
  padding: 8px 0;
}

.chat-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.chat-toolbar {
  height: 54px;
  padding: 0 20px;
  border-bottom: 1px solid #e5e7eb;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.toolbar-left {
  display: flex;
  align-items: center;
  gap: 8px;
}

.toolbar-label {
  font-size: 13px;
  color: #475569;
  white-space: nowrap;
}

.toolbar-tip {
  font-size: 12px;
  color: #94a3b8;
}

.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
  /* 参考 Gemini 风格：上半部纯净留白，底部柔和过渡到通透冰蓝 */
  background:
    radial-gradient(
      ellipse 80% 50% at 18% 100%,
      rgba(166, 213, 255, 0.42) 0%,
      transparent 65%
    ),
    radial-gradient(
      ellipse 75% 55% at 85% 95%,
      rgba(186, 222, 255, 0.48) 0%,
      transparent 65%
    ),
    linear-gradient(180deg, #ffffff 0%, #ffffff 48%, #eef5ff 78%, #d8ebff 100%);
}

.welcome {
  max-width: 600px;
  margin: 64px auto 0;
  text-align: center;
}

.welcome h2 {
  margin: 14px 0 8px;
  font-size: 20px;
  color: #1f2937;
}

.welcome p {
  margin: 0 0 24px;
  font-size: 13px;
  color: #6b7280;
  line-height: 1.6;
}

.quick-prompts {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
}

.message-row {
  display: flex;
  margin-bottom: 16px;
}

.message-row.user {
  justify-content: flex-end;
}

.message-row.assistant {
  justify-content: flex-start;
}

.bubble {
  max-width: 78%;
  padding: 12px 16px;
  border-radius: 12px;
  font-size: 14px;
  line-height: 1.65;
  word-break: break-word;
}

.message-row.user .bubble {
  background: #2563eb;
  color: #ffffff;
  border-bottom-right-radius: 4px;
}

.message-row.assistant .bubble {
  background: #ffffff;
  color: #1f2937;
  border: 1px solid #e5e7eb;
  border-bottom-left-radius: 4px;
}

.status-hint {
  font-size: 12px;
  color: #2563eb;
  margin-bottom: 6px;
}

.bubble-content {
  white-space: pre-wrap;
}

.cursor {
  display: inline-block;
  margin-left: 2px;
  color: #2563eb;
  animation: blink 1s steps(2, start) infinite;
}

@keyframes blink {
  to {
    visibility: hidden;
  }
}

.sources-collapse {
  margin-top: 12px;
  border-top: 1px solid #f1f5f9;
}

.source-item {
  padding: 8px 10px;
  background: #f8fafc;
  border-radius: 6px;
  margin-bottom: 8px;
}

.source-item:last-child {
  margin-bottom: 0;
}

.source-meta {
  font-size: 12px;
  font-weight: 600;
  color: #334155;
  margin-bottom: 4px;
}

.source-text {
  font-size: 12px;
  color: #475569;
  white-space: pre-wrap;
  line-height: 1.5;
}

.chat-input-bar {
  padding: 14px 20px;
  border-top: 1px solid rgba(191, 219, 254, 0.6);
  background: linear-gradient(180deg, #dceeff 0%, #d1e7ff 100%);
  display: flex;
  gap: 12px;
  align-items: flex-end;
}

.input-actions {
  display: flex;
  align-items: center;
}
</style>
