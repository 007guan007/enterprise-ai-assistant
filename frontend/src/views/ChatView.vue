<script setup lang="ts">
import {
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
  resumeAssistantChat,
  streamAssistantChat,
  type ConversationItem,
  type InterruptPayload,
  type KnowledgeBaseOption,
  type SearchSourceItem,
} from '@/api/assistant'

/** 前端展示用的消息模型：在后端 role/content 基础上扩展流式状态、引用来源与人工确认卡片 */
interface DisplayMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  statusText?: string
  sources?: SearchSourceItem[]
  streaming?: boolean
  interrupt?: InterruptPayload
  interruptState?: 'pending' | 'submitting' | 'approved' | 'rejected'
  originUserMessage?: string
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
  '帮我请 2026-12-22 到 2026-12-23 的年假，事由回家探亲',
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
        onInterrupt(payload) {
          // 写操作触发人工确认挂起：在气泡内渲染确认卡片，等待用户点击确认或取消
          activeMsg.statusText = ''
          activeMsg.streaming = false
          activeMsg.interrupt = payload
          activeMsg.interruptState = 'pending'
          activeMsg.originUserMessage = text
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
      if (!activeMsg.content && !activeMsg.interrupt) {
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

    // 如果中途出错且未吐出任何内容或确认卡片，移除空占位并把问题还原回输入框方便重试
    if (receivedError && !activeMsg.content && !activeMsg.interrupt) {
      messages.value.pop()
      messages.value.pop()
      inputText.value = text
    }
  }
}

/** 用户点击确认卡片的「确认提交 / 取消」：调用恢复接口继续流式输出 */
async function handleResumeDecision(
  msg: DisplayMessage,
  approved: boolean,
): Promise<void> {
  if (!msg.interrupt || msg.interruptState !== 'pending' || sending.value) {
    return
  }

  msg.interruptState = 'submitting'
  msg.streaming = true
  msg.statusText = approved ? '正在提交请假申请...' : '正在取消申请...'
  sending.value = true
  abortController = new AbortController()

  let succeeded = false
  try {
    await resumeAssistantChat(
      {
        thread_id: msg.interrupt.thread_id,
        approved,
        message: msg.originUserMessage || msg.interrupt.summary,
        conversation_id:
          msg.interrupt.conversation_id ?? currentConversationId.value,
      },
      {
        onStatus() {
          msg.statusText = approved ? '正在写入业务系统...' : '正在处理取消...'
        },
        onToken(content) {
          msg.statusText = ''
          msg.content += content
          void scrollToBottom()
        },
        onSources(sources) {
          msg.sources = sources
          void scrollToBottom()
        },
        onDone(conversationId) {
          succeeded = true
          currentConversationId.value = conversationId
          msg.interruptState = approved ? 'approved' : 'rejected'
          msg.statusText = ''
          msg.streaming = false
          void refreshConversations()
        },
        onError(message) {
          ElMessage.error(message)
        },
      },
      abortController.signal,
    )
  } catch (err) {
    if (!(err instanceof DOMException && err.name === 'AbortError')) {
      const errText =
        err instanceof Error ? err.message : '操作恢复失败，请稍后重试'
      ElMessage.error(errText)
    }
  } finally {
    msg.streaming = false
    msg.statusText = ''
    if (!succeeded && msg.interruptState === 'submitting') {
      msg.interruptState = 'pending'
    }
    sending.value = false
    abortController = null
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
        <div class="message-container">
          <!-- 空对话欢迎引导 -->
          <div v-if="messages.length === 0 && !loadingMessages" class="welcome">
            <div class="welcome-spark">
              <svg viewBox="0 0 24 24" width="30" height="30" fill="none">
                <path
                  d="M12 2L14.8 9.2L22 12L14.8 14.8L12 22L9.2 14.8L2 12L9.2 9.2L12 2Z"
                  fill="url(#welcome-grad)"
                />
                <defs>
                  <linearGradient id="welcome-grad" x1="2" y1="2" x2="22" y2="22">
                    <stop stop-color="#2563eb" />
                    <stop offset="0.5" stop-color="#4f46e5" />
                    <stop offset="1" stop-color="#06b6d4" />
                  </linearGradient>
                </defs>
              </svg>
            </div>
            <h2>你好，有什么可以帮你？</h2>
            <p>
              可直接询问公司制度流程（在上方关联知识库），或查询本人的年假余额、请假与报销进度
            </p>
            <div class="quick-prompts">
              <button
                v-for="prompt in QUICK_PROMPTS"
                :key="prompt"
                type="button"
                class="prompt-card"
                @click="handleSend(prompt)"
              >
                <span class="prompt-card-text">{{ prompt }}</span>
                <span class="prompt-card-arrow">→</span>
              </button>
            </div>
          </div>

          <!-- 气泡消息列表 -->
          <div
            v-for="msg in messages"
            :key="msg.id"
            class="message-row"
            :class="msg.role"
          >
            <div v-if="msg.role === 'assistant'" class="assistant-avatar">
              <svg viewBox="0 0 24 24" width="16" height="16" fill="none">
                <path
                  d="M12 2L14.8 9.2L22 12L14.8 14.8L12 22L9.2 14.8L2 12L9.2 9.2L12 2Z"
                  fill="url(#avatar-grad)"
                />
                <defs>
                  <linearGradient id="avatar-grad" x1="2" y1="2" x2="22" y2="22">
                    <stop stop-color="#2563eb" />
                    <stop offset="1" stop-color="#6366f1" />
                  </linearGradient>
                </defs>
              </svg>
            </div>

            <div class="bubble">
              <div v-if="msg.statusText" class="status-hint">
                <span class="pulse-dot" />
                <span>{{ msg.statusText }}</span>
              </div>

              <div v-if="msg.content || msg.streaming" class="bubble-content">
                {{ msg.content }}<span v-if="msg.streaming" class="cursor">▍</span>
              </div>

              <!-- 写操作人工确认卡片（LangGraph interrupt Human-in-the-Loop） -->
              <div v-if="msg.interrupt" class="interrupt-card">
                <div class="interrupt-header">
                  <span class="interrupt-title">{{ msg.interrupt.title }}</span>
                  <el-tag
                    v-if="msg.interruptState === 'approved'"
                    type="success"
                    size="small"
                  >
                    已确认提交
                  </el-tag>
                  <el-tag
                    v-else-if="msg.interruptState === 'rejected'"
                    type="info"
                    size="small"
                  >
                    已取消
                  </el-tag>
                  <el-tag v-else type="warning" size="small">待你确认</el-tag>
                </div>

                <div class="interrupt-details">
                  <div class="interrupt-row">
                    <span class="interrupt-label">请假类型</span>
                    <span>{{ msg.interrupt.payload.leave_type_label || '-' }}</span>
                  </div>
                  <div class="interrupt-row">
                    <span class="interrupt-label">请假日期</span>
                    <span>
                      {{ msg.interrupt.payload.start_date }} 至
                      {{ msg.interrupt.payload.end_date }}
                      （共 {{ msg.interrupt.payload.days }} 天）
                    </span>
                  </div>
                  <div class="interrupt-row">
                    <span class="interrupt-label">请假事由</span>
                    <span>{{ msg.interrupt.payload.reason || '未填写' }}</span>
                  </div>
                </div>

                <div
                  v-if="
                    msg.interruptState === 'pending' ||
                    msg.interruptState === 'submitting'
                  "
                  class="interrupt-actions"
                >
                  <el-button
                    type="primary"
                    size="small"
                    :loading="msg.interruptState === 'submitting'"
                    :disabled="sending"
                    @click="handleResumeDecision(msg, true)"
                  >
                    确认提交
                  </el-button>
                  <el-button
                    size="small"
                    :disabled="sending"
                    @click="handleResumeDecision(msg, false)"
                  >
                    取消
                  </el-button>
                </div>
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
      </div>

      <!-- 底部输入栏：悬浮圆角输入卡片 -->
      <footer class="chat-input-bar">
        <div class="composer-card">
          <el-input
            v-model="inputText"
            type="textarea"
            :autosize="{ minRows: 2, maxRows: 5 }"
            resize="none"
            placeholder="输入问题，例如：我还剩几天年假，申请年假有什么规定？"
            :disabled="sending"
            class="composer-input"
            @keydown="handleKeydown"
          />
          <div class="composer-footer">
            <span class="composer-hint">Enter 发送 · Shift + Enter 换行</span>
            <div class="input-actions">
              <el-button
                v-if="sending"
                type="warning"
                round
                size="small"
                :icon="VideoPause"
                @click="handleStop"
              >
                停止生成
              </el-button>
              <el-button
                v-else
                type="primary"
                round
                size="small"
                :icon="Position"
                :disabled="!inputText.trim()"
                @click="handleSend()"
              >
                发送
              </el-button>
            </div>
          </div>
        </div>
      </footer>
    </section>
  </div>
</template>

<style scoped>
.chat-page {
  display: flex;
  height: calc(100vh - 100px);
  background: #ffffff;
  border: 1px solid #e2e8f0;
  border-radius: 16px;
  box-shadow: 0 4px 20px rgba(15, 23, 42, 0.04);
  overflow: hidden;
}

.history-panel {
  width: 264px;
  border-right: 1px solid #e2e8f0;
  display: flex;
  flex-direction: column;
  background: #f8fafc;
}

.history-header {
  padding: 14px;
  border-bottom: 1px solid #e2e8f0;
}

.new-chat-btn {
  width: 100%;
  height: 38px;
  border-radius: 10px;
  font-weight: 500;
}

.history-list {
  flex: 1;
  overflow-y: auto;
  padding: 10px;
}

.history-item {
  padding: 10px 12px;
  border-radius: 10px;
  cursor: pointer;
  margin-bottom: 4px;
  transition: all 0.16s ease;
  border: 1px solid transparent;
}

.history-item:hover {
  background-color: #eef2f7;
}

.history-item.active {
  background-color: #eff6ff;
  border-color: #bfdbfe;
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
  /* 整块右侧画布共用同一层渐变，消除输入区上方的背景断层 */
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

.chat-toolbar {
  height: 56px;
  padding: 0 24px;
  background: rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid #f1f5f9;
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
  font-weight: 500;
  color: #475569;
  white-space: nowrap;
}

.toolbar-tip {
  font-size: 12px;
  color: #64748b;
  background: #f1f5f9;
  padding: 4px 10px;
  border-radius: 999px;
}

.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 24px;
  background: transparent;
}

.message-container {
  max-width: 820px;
  margin: 0 auto;
}

.welcome {
  max-width: 680px;
  margin: 56px auto 0;
  text-align: center;
}

.welcome-spark {
  width: 56px;
  height: 56px;
  margin: 0 auto 18px;
  border-radius: 18px;
  background: linear-gradient(135deg, #eff6ff 0%, #e0e7ff 100%);
  border: 1px solid rgba(59, 130, 246, 0.18);
  box-shadow: 0 8px 24px rgba(37, 99, 235, 0.12);
  display: flex;
  align-items: center;
  justify-content: center;
}

.welcome h2 {
  margin: 0 0 10px;
  font-size: 24px;
  font-weight: 600;
  color: #0f172a;
  letter-spacing: -0.02em;
}

.welcome p {
  margin: 0 0 28px;
  font-size: 14px;
  color: #64748b;
  line-height: 1.6;
}

.quick-prompts {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  text-align: left;
}

.prompt-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 14px 16px;
  background: rgba(255, 255, 255, 0.85);
  border: 1px solid #e2e8f0;
  border-radius: 14px;
  cursor: pointer;
  font-family: inherit;
  font-size: 13px;
  line-height: 1.5;
  color: #334155;
  box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03);
  transition: all 0.2s ease;
}

.prompt-card:hover {
  background: #ffffff;
  border-color: #93c5fd;
  color: #1d4ed8;
  transform: translateY(-2px);
  box-shadow: 0 8px 20px rgba(37, 99, 235, 0.08);
}

.prompt-card-arrow {
  color: #94a3b8;
  font-size: 14px;
  flex-shrink: 0;
  transition: transform 0.2s ease;
}

.prompt-card:hover .prompt-card-arrow {
  color: #2563eb;
  transform: translateX(3px);
}

.message-row {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  margin-bottom: 20px;
}

.message-row.user {
  justify-content: flex-end;
}

.message-row.assistant {
  justify-content: flex-start;
}

.assistant-avatar {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  background: linear-gradient(135deg, #eff6ff 0%, #e0e7ff 100%);
  border: 1px solid rgba(59, 130, 246, 0.2);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-top: 2px;
}

.bubble {
  max-width: 78%;
  padding: 13px 17px;
  border-radius: 16px;
  font-size: 14px;
  line-height: 1.7;
  word-break: break-word;
}

.message-row.user .bubble {
  background: linear-gradient(135deg, #2563eb 0%, #3b82f6 100%);
  color: #ffffff;
  border-bottom-right-radius: 4px;
  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.2);
}

.message-row.assistant .bubble {
  background: rgba(255, 255, 255, 0.95);
  color: #1e293b;
  border: 1px solid #e2e8f0;
  border-top-left-radius: 4px;
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
}

.status-hint {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  font-weight: 500;
  color: #2563eb;
  background: #eff6ff;
  padding: 4px 10px;
  border-radius: 999px;
  margin-bottom: 8px;
}

.pulse-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #2563eb;
  animation: pulse 1.2s ease-in-out infinite;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 0.35;
    transform: scale(0.85);
  }
  50% {
    opacity: 1;
    transform: scale(1.15);
  }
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
  padding: 10px 12px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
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
  line-height: 1.55;
}

.chat-input-bar {
  padding: 12px 24px 18px;
  background: transparent;
}

.composer-card {
  max-width: 820px;
  margin: 0 auto;
  background: rgba(255, 255, 255, 0.96);
  border: 1px solid rgba(147, 197, 253, 0.65);
  border-radius: 18px;
  padding: 10px 14px 10px;
  box-shadow: 0 8px 24px rgba(37, 99, 235, 0.08);
  transition: border-color 0.2s, box-shadow 0.2s;
}

.composer-card:focus-within {
  border-color: #3b82f6;
  box-shadow: 0 10px 28px rgba(37, 99, 235, 0.14);
}

.composer-input :deep(.el-textarea__inner) {
  border: none !important;
  box-shadow: none !important;
  background: transparent !important;
  padding: 4px 2px;
  font-size: 14px;
  line-height: 1.6;
}

.composer-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 6px;
  padding-top: 6px;
  border-top: 1px solid #f1f5f9;
}

.composer-hint {
  font-size: 11px;
  color: #94a3b8;
}

.input-actions {
  display: flex;
  align-items: center;
}

.interrupt-card {
  margin-top: 10px;
  padding: 12px 14px;
  border-radius: 12px;
  background: #f8fafc;
  border: 1px solid #dbeafe;
}

.interrupt-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}

.interrupt-title {
  font-size: 14px;
  font-weight: 600;
  color: #1e3a8a;
}

.interrupt-details {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
  color: #334155;
}

.interrupt-row {
  display: flex;
  gap: 10px;
}

.interrupt-label {
  width: 60px;
  flex-shrink: 0;
  color: #64748b;
}

.interrupt-actions {
  display: flex;
  gap: 8px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px solid #e2e8f0;
}
</style>
