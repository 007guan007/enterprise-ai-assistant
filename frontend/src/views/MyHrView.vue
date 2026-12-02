<script setup lang="ts">
import { Plus, Refresh } from '@element-plus/icons-vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { onMounted, reactive, ref } from 'vue'

import {
  createLeaveApplicationApi,
  createReimbursementApi,
  getMyLeaveApplicationsApi,
  getMyLeaveBalanceApi,
  getMyReimbursementsApi,
  type LeaveApplicationCreatePayload,
  type LeaveApplicationItem,
  type LeaveBalanceResponse,
  type ReimbursementCreatePayload,
  type ReimbursementItem,
} from '@/api/hr'

const LEAVE_TYPE_OPTIONS = [
  { value: 'annual', label: '年假' },
  { value: 'sick', label: '病假' },
  { value: 'personal', label: '事假' },
  { value: 'other', label: '其他' },
]

const REIMBURSEMENT_TYPE_OPTIONS = [
  { value: 'travel', label: '差旅' },
  { value: 'office', label: '办公用品' },
  { value: 'meal', label: '餐饮' },
  { value: 'other', label: '其他' },
]

const LEAVE_TYPE_LABELS: Record<string, string> = {
  annual: '年假',
  sick: '病假',
  personal: '事假',
  other: '其他',
}

const REIMBURSEMENT_TYPE_LABELS: Record<string, string> = {
  travel: '差旅',
  office: '办公用品',
  meal: '餐饮',
  other: '其他',
}

const STATUS_META: Record<
  string,
  { label: string; type: 'warning' | 'success' | 'danger' | 'info' }
> = {
  pending: { label: '待审批', type: 'warning' },
  approved: { label: '已通过', type: 'success' },
  rejected: { label: '已驳回', type: 'danger' },
}

const currentYear = new Date().getFullYear()
const selectedYear = ref<number>(currentYear)
const yearOptions = [currentYear - 1, currentYear, currentYear + 1]

const balance = ref<LeaveBalanceResponse | null>(null)
const balanceMissing = ref(false)
const loadingBalance = ref(false)

const activeTab = ref<'leave' | 'reimbursement'>('leave')
const leaveList = ref<LeaveApplicationItem[]>([])
const reimbursementList = ref<ReimbursementItem[]>([])
const loadingLists = ref(false)

// 发起请假弹窗状态
const leaveDialogVisible = ref(false)
const submittingLeave = ref(false)
const leaveFormRef = ref<FormInstance>()
const leaveForm = reactive<LeaveApplicationCreatePayload>({
  leave_type: 'annual',
  start_date: '',
  end_date: '',
  reason: '',
})
const leaveRules: FormRules<LeaveApplicationCreatePayload> = {
  leave_type: [{ required: true, message: '请选择请假类型', trigger: 'change' }],
  start_date: [{ required: true, message: '请选择开始日期', trigger: 'change' }],
  end_date: [{ required: true, message: '请选择结束日期', trigger: 'change' }],
}

// 发起报销弹窗状态
const reimbursementDialogVisible = ref(false)
const submittingReimbursement = ref(false)
const reimbursementFormRef = ref<FormInstance>()
const reimbursementForm = reactive<ReimbursementCreatePayload>({
  reimbursement_type: 'travel',
  amount: 100,
  description: '',
})
const reimbursementRules: FormRules<ReimbursementCreatePayload> = {
  reimbursement_type: [
    { required: true, message: '请选择报销类型', trigger: 'change' },
  ],
  amount: [{ required: true, message: '请输入报销金额', trigger: 'blur' }],
}

function getStatusMeta(status: string) {
  return STATUS_META[status] ?? { label: status, type: 'info' as const }
}

function formatDateTime(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('zh-CN', { hour12: false })
}

async function fetchBalance(): Promise<void> {
  loadingBalance.value = true
  balanceMissing.value = false
  try {
    balance.value = await getMyLeaveBalanceApi(selectedYear.value)
  } catch {
    balance.value = null
    balanceMissing.value = true
  } finally {
    loadingBalance.value = false
  }
}

async function fetchLists(): Promise<void> {
  loadingLists.value = true
  try {
    const [leaves, reimbursements] = await Promise.all([
      getMyLeaveApplicationsApi(),
      getMyReimbursementsApi(),
    ])
    leaveList.value = leaves
    reimbursementList.value = reimbursements
  } finally {
    loadingLists.value = false
  }
}

async function refreshAll(): Promise<void> {
  await Promise.all([fetchBalance(), fetchLists()])
}

function openLeaveDialog(): void {
  leaveForm.leave_type = 'annual'
  leaveForm.start_date = ''
  leaveForm.end_date = ''
  leaveForm.reason = ''
  leaveDialogVisible.value = true
}

async function handleSubmitLeave(): Promise<void> {
  if (!leaveFormRef.value) return
  const valid = await leaveFormRef.value.validate().catch(() => false)
  if (!valid) return

  if (leaveForm.end_date < leaveForm.start_date) {
    ElMessage.warning('结束日期不能早于开始日期')
    return
  }

  submittingLeave.value = true
  try {
    await createLeaveApplicationApi({
      leave_type: leaveForm.leave_type,
      start_date: leaveForm.start_date,
      end_date: leaveForm.end_date,
      reason: leaveForm.reason?.trim() || null,
    })
    ElMessage.success('请假申请已提交，等待审批')
    leaveDialogVisible.value = false
    await fetchLists()
  } finally {
    submittingLeave.value = false
  }
}

function openReimbursementDialog(): void {
  reimbursementForm.reimbursement_type = 'travel'
  reimbursementForm.amount = 100
  reimbursementForm.description = ''
  reimbursementDialogVisible.value = true
}

async function handleSubmitReimbursement(): Promise<void> {
  if (!reimbursementFormRef.value) return
  const valid = await reimbursementFormRef.value.validate().catch(() => false)
  if (!valid) return

  if (reimbursementForm.amount <= 0) {
    ElMessage.warning('报销金额必须大于 0')
    return
  }

  submittingReimbursement.value = true
  try {
    await createReimbursementApi({
      reimbursement_type: reimbursementForm.reimbursement_type,
      amount: reimbursementForm.amount,
      description: reimbursementForm.description?.trim() || null,
    })
    ElMessage.success('报销申请已提交，等待审批')
    reimbursementDialogVisible.value = false
    await fetchLists()
  } finally {
    submittingReimbursement.value = false
  }
}

onMounted(() => {
  void refreshAll()
})
</script>

<template>
  <div class="hr-page">
    <!-- 顶部：年假余额卡片 -->
    <el-card v-loading="loadingBalance" shadow="never" class="balance-card">
      <div class="balance-header">
        <div class="balance-title">我的年假余额</div>
        <div class="balance-controls">
          <el-select
            v-model="selectedYear"
            size="small"
            style="width: 110px"
            @change="fetchBalance"
          >
            <el-option
              v-for="y in yearOptions"
              :key="y"
              :label="`${y} 年`"
              :value="y"
            />
          </el-select>
          <el-button size="small" :icon="Refresh" @click="refreshAll">
            刷新
          </el-button>
        </div>
      </div>

      <div v-if="balance" class="balance-metrics">
        <div class="metric">
          <span class="metric-label">年度总额（天）</span>
          <span class="metric-value">{{ balance.total_days }}</span>
        </div>
        <div class="metric">
          <span class="metric-label">已使用（天）</span>
          <span class="metric-value used">{{ balance.used_days }}</span>
        </div>
        <div class="metric">
          <span class="metric-label">剩余可用（天）</span>
          <span class="metric-value remaining">{{ balance.remaining_days }}</span>
        </div>
      </div>

      <el-empty
        v-else-if="balanceMissing"
        :description="`${selectedYear} 年暂无年假余额记录`"
        :image-size="48"
      />
    </el-card>

    <!-- 下方：我的请假与报销记录 -->
    <el-card shadow="never" class="records-card">
      <div class="records-toolbar">
        <el-tabs v-model="activeTab" class="records-tabs">
          <el-tab-pane :label="`我的请假记录 (${leaveList.length})`" name="leave" />
          <el-tab-pane
            :label="`我的报销记录 (${reimbursementList.length})`"
            name="reimbursement"
          />
        </el-tabs>

        <div class="records-actions">
          <el-button
            v-if="activeTab === 'leave'"
            type="primary"
            :icon="Plus"
            @click="openLeaveDialog"
          >
            发起请假
          </el-button>
          <el-button
            v-else
            type="primary"
            :icon="Plus"
            @click="openReimbursementDialog"
          >
            发起报销
          </el-button>
        </div>
      </div>

      <el-table
        v-if="activeTab === 'leave'"
        v-loading="loadingLists"
        :data="leaveList"
        stripe
        empty-text="暂无请假记录"
      >
        <el-table-column prop="id" label="单号" width="76" />
        <el-table-column label="类型" width="100">
          <template #default="{ row }">
            {{ LEAVE_TYPE_LABELS[row.leave_type] ?? row.leave_type }}
          </template>
        </el-table-column>
        <el-table-column label="请假日期" min-width="210">
          <template #default="{ row }">
            {{ row.start_date }} 至 {{ row.end_date }}
          </template>
        </el-table-column>
        <el-table-column prop="days" label="天数" width="90" />
        <el-table-column prop="reason" label="事由" min-width="180">
          <template #default="{ row }">
            {{ row.reason || '-' }}
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="getStatusMeta(row.status).type" size="small">
              {{ getStatusMeta(row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="提交时间" width="175">
          <template #default="{ row }">
            {{ formatDateTime(row.created_at) }}
          </template>
        </el-table-column>
      </el-table>

      <el-table
        v-else
        v-loading="loadingLists"
        :data="reimbursementList"
        stripe
        empty-text="暂无报销记录"
      >
        <el-table-column prop="id" label="单号" width="76" />
        <el-table-column label="报销类型" width="110">
          <template #default="{ row }">
            {{
              REIMBURSEMENT_TYPE_LABELS[row.reimbursement_type] ??
              row.reimbursement_type
            }}
          </template>
        </el-table-column>
        <el-table-column label="金额（元）" width="130">
          <template #default="{ row }">
            ¥ {{ row.amount }}
          </template>
        </el-table-column>
        <el-table-column prop="description" label="报销说明" min-width="220">
          <template #default="{ row }">
            {{ row.description || '-' }}
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="getStatusMeta(row.status).type" size="small">
              {{ getStatusMeta(row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="提交时间" width="175">
          <template #default="{ row }">
            {{ formatDateTime(row.created_at) }}
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 弹窗：发起请假 -->
    <el-dialog v-model="leaveDialogVisible" title="发起请假申请" width="460px">
      <el-form
        ref="leaveFormRef"
        :model="leaveForm"
        :rules="leaveRules"
        label-width="88px"
      >
        <el-form-item label="请假类型" prop="leave_type">
          <el-select v-model="leaveForm.leave_type" style="width: 100%">
            <el-option
              v-for="opt in LEAVE_TYPE_OPTIONS"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="开始日期" prop="start_date">
          <el-date-picker
            v-model="leaveForm.start_date"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="选择开始日期"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="结束日期" prop="end_date">
          <el-date-picker
            v-model="leaveForm.end_date"
            type="date"
            value-format="YYYY-MM-DD"
            placeholder="选择结束日期"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="请假事由" prop="reason">
          <el-input
            v-model="leaveForm.reason"
            type="textarea"
            :rows="3"
            placeholder="选填：说明请假原因"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="leaveDialogVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="submittingLeave"
          @click="handleSubmitLeave"
        >
          提交申请
        </el-button>
      </template>
    </el-dialog>

    <!-- 弹窗：发起报销 -->
    <el-dialog
      v-model="reimbursementDialogVisible"
      title="发起报销申请"
      width="460px"
    >
      <el-form
        ref="reimbursementFormRef"
        :model="reimbursementForm"
        :rules="reimbursementRules"
        label-width="88px"
      >
        <el-form-item label="报销类型" prop="reimbursement_type">
          <el-select
            v-model="reimbursementForm.reimbursement_type"
            style="width: 100%"
          >
            <el-option
              v-for="opt in REIMBURSEMENT_TYPE_OPTIONS"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="报销金额" prop="amount">
          <el-input-number
            v-model="reimbursementForm.amount"
            :min="0.01"
            :precision="2"
            :step="50"
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item label="报销说明" prop="description">
          <el-input
            v-model="reimbursementForm.description"
            type="textarea"
            :rows="3"
            placeholder="选填：说明费用事由与明细"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="reimbursementDialogVisible = false">取消</el-button>
        <el-button
          type="primary"
          :loading="submittingReimbursement"
          @click="handleSubmitReimbursement"
        >
          提交申请
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.hr-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.balance-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.balance-title {
  font-size: 16px;
  font-weight: 600;
  color: #1f2937;
}

.balance-controls {
  display: flex;
  align-items: center;
  gap: 8px;
}

.balance-metrics {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
}

.metric {
  padding: 18px 22px;
  background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%);
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}

.metric:hover {
  transform: translateY(-2px);
  box-shadow: 0 6px 16px rgba(15, 23, 42, 0.05);
}

.metric-label {
  font-size: 13px;
  color: #64748b;
}

.metric-value {
  font-size: 28px;
  font-weight: 600;
  color: #1e293b;
}

.metric-value.used {
  color: #d97706;
}

.metric-value.remaining {
  color: #2563eb;
}

.records-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.records-tabs :deep(.el-tabs__header) {
  margin-bottom: 0;
}
</style>
