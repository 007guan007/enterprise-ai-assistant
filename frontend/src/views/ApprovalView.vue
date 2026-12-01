<script setup lang="ts">
import { Refresh } from '@element-plus/icons-vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, ref } from 'vue'

import {
  approveLeaveApplicationApi,
  approveReimbursementApi,
  getPendingLeaveApplicationsApi,
  getPendingReimbursementsApi,
  type LeaveApplicationItem,
  type ReimbursementItem,
} from '@/api/hr'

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

const activeTab = ref<'leave' | 'reimbursement'>('leave')
const pendingLeaves = ref<LeaveApplicationItem[]>([])
const pendingReimbursements = ref<ReimbursementItem[]>([])
const loading = ref(false)

function formatDateTime(iso: string): string {
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? ''
    : d.toLocaleString('zh-CN', { hour12: false })
}

async function fetchPendingAll(): Promise<void> {
  loading.value = true
  try {
    const [leaves, reimbursements] = await Promise.all([
      getPendingLeaveApplicationsApi(),
      getPendingReimbursementsApi(),
    ])
    pendingLeaves.value = leaves
    pendingReimbursements.value = reimbursements
  } finally {
    loading.value = false
  }
}

/** 弹窗填写审批意见后执行请假审批（年假通过由后端同事务扣减余额） */
async function handleApproveLeave(
  row: LeaveApplicationItem,
  result: 'approved' | 'rejected',
): Promise<void> {
  const actionLabel = result === 'approved' ? '通过' : '驳回'
  let comment: string | null = null
  try {
    const promptRes = await ElMessageBox.prompt(
      `确定${actionLabel}单号 #${row.id} 的请假申请（${row.days} 天）吗？可填写审批意见（选填）：`,
      `请假审批 · ${actionLabel}`,
      {
        confirmButtonText: `确认${actionLabel}`,
        cancelButtonText: '取消',
        inputPlaceholder: '选填审批意见',
      },
    )
    comment = promptRes.value?.trim() || null
  } catch {
    return
  }

  await approveLeaveApplicationApi(row.id, { result, comment })
  ElMessage.success(`已完成请假审批（${actionLabel}）`)
  await fetchPendingAll()
}

/** 弹窗填写审批意见后执行报销审批 */
async function handleApproveReimbursement(
  row: ReimbursementItem,
  result: 'approved' | 'rejected',
): Promise<void> {
  const actionLabel = result === 'approved' ? '通过' : '驳回'
  let comment: string | null = null
  try {
    const promptRes = await ElMessageBox.prompt(
      `确定${actionLabel}单号 #${row.id} 的报销申请（¥${row.amount}）吗？可填写审批意见（选填）：`,
      `报销审批 · ${actionLabel}`,
      {
        confirmButtonText: `确认${actionLabel}`,
        cancelButtonText: '取消',
        inputPlaceholder: '选填审批意见',
      },
    )
    comment = promptRes.value?.trim() || null
  } catch {
    return
  }

  await approveReimbursementApi(row.id, { result, comment })
  ElMessage.success(`已完成报销审批（${actionLabel}）`)
  await fetchPendingAll()
}

onMounted(() => {
  void fetchPendingAll()
})
</script>

<template>
  <el-card shadow="never">
    <div class="approval-toolbar">
      <el-tabs v-model="activeTab" class="approval-tabs">
        <el-tab-pane
          :label="`待审批请假 (${pendingLeaves.length})`"
          name="leave"
        />
        <el-tab-pane
          :label="`待审批报销 (${pendingReimbursements.length})`"
          name="reimbursement"
        />
      </el-tabs>

      <el-button :icon="Refresh" @click="fetchPendingAll">刷新</el-button>
    </div>

    <el-table
      v-if="activeTab === 'leave'"
      v-loading="loading"
      :data="pendingLeaves"
      stripe
      empty-text="当前没有待审批的请假申请"
    >
      <el-table-column prop="id" label="单号" width="76" />
      <el-table-column prop="employee_id" label="员工 ID" width="96" />
      <el-table-column label="请假类型" width="100">
        <template #default="{ row }">
          {{ LEAVE_TYPE_LABELS[row.leave_type] ?? row.leave_type }}
        </template>
      </el-table-column>
      <el-table-column label="请假日期" min-width="210">
        <template #default="{ row }">
          {{ row.start_date }} 至 {{ row.end_date }}
        </template>
      </el-table-column>
      <el-table-column prop="days" label="天数" width="88" />
      <el-table-column prop="reason" label="事由" min-width="180">
        <template #default="{ row }">
          {{ row.reason || '-' }}
        </template>
      </el-table-column>
      <el-table-column label="提交时间" width="175">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button
            link
            type="success"
            size="small"
            @click="handleApproveLeave(row, 'approved')"
          >
            通过
          </el-button>
          <el-button
            link
            type="danger"
            size="small"
            @click="handleApproveLeave(row, 'rejected')"
          >
            驳回
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-table
      v-else
      v-loading="loading"
      :data="pendingReimbursements"
      stripe
      empty-text="当前没有待审批的报销申请"
    >
      <el-table-column prop="id" label="单号" width="76" />
      <el-table-column prop="employee_id" label="员工 ID" width="96" />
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
      <el-table-column label="提交时间" width="175">
        <template #default="{ row }">
          {{ formatDateTime(row.created_at) }}
        </template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button
            link
            type="success"
            size="small"
            @click="handleApproveReimbursement(row, 'approved')"
          >
            通过
          </el-button>
          <el-button
            link
            type="danger"
            size="small"
            @click="handleApproveReimbursement(row, 'rejected')"
          >
            驳回
          </el-button>
        </template>
      </el-table-column>
    </el-table>
  </el-card>
</template>

<style scoped>
.approval-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.approval-tabs :deep(.el-tabs__header) {
  margin-bottom: 0;
}
</style>
