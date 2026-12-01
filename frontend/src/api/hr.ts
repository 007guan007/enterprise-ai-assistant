import request from '@/utils/request'

/** 年假余额响应，对齐后端 schemas/leave_balance.py::LeaveBalanceResponse */
export interface LeaveBalanceResponse {
  employee_id: number
  year: number
  total_days: string | number
  used_days: string | number
  remaining_days: string | number
}

/** 请假申请响应，对齐后端 schemas/leave_application.py::LeaveApplicationResponse */
export interface LeaveApplicationItem {
  id: number
  employee_id: number
  leave_type: string
  start_date: string
  end_date: string
  days: string | number
  reason: string | null
  status: 'pending' | 'approved' | 'rejected' | string
  created_at: string
}

/** 提交请假申请参数（天数由后端按起止日期计算） */
export interface LeaveApplicationCreatePayload {
  leave_type: string
  start_date: string
  end_date: string
  reason?: string | null
}

/** 报销申请响应，对齐后端 schemas/reimbursement.py::ReimbursementApplicationResponse */
export interface ReimbursementItem {
  id: number
  employee_id: number
  reimbursement_type: string
  amount: string | number
  description: string | null
  status: 'pending' | 'approved' | 'rejected' | string
  created_at: string
}

/** 提交报销申请参数 */
export interface ReimbursementCreatePayload {
  reimbursement_type: string
  amount: number
  description?: string | null
}

/** 审批操作参数（请假与报销共用同一契约） */
export interface ApprovalPayload {
  result: 'approved' | 'rejected'
  comment?: string | null
}

/** 查询当前登录员工指定年份的年假余额 */
export function getMyLeaveBalanceApi(
  year: number,
): Promise<LeaveBalanceResponse> {
  return request.get<LeaveBalanceResponse>(`/leave-balances/me/${year}`)
}

/** 查询当前登录员工的请假申请列表 */
export function getMyLeaveApplicationsApi(): Promise<LeaveApplicationItem[]> {
  return request.get<LeaveApplicationItem[]>('/leave-applications/me')
}

/** 提交请假申请 */
export function createLeaveApplicationApi(
  data: LeaveApplicationCreatePayload,
): Promise<LeaveApplicationItem> {
  return request.post<LeaveApplicationItem>('/leave-applications', data)
}

/** 查询待审批的请假申请（HR / 系统管理员） */
export function getPendingLeaveApplicationsApi(): Promise<
  LeaveApplicationItem[]
> {
  return request.get<LeaveApplicationItem[]>('/leave-applications/pending')
}

/** 审批请假申请（HR / 系统管理员） */
export function approveLeaveApplicationApi(
  applicationId: number,
  data: ApprovalPayload,
): Promise<LeaveApplicationItem> {
  return request.post<LeaveApplicationItem>(
    `/leave-applications/${applicationId}/approve`,
    data,
  )
}

/** 查询当前登录员工的报销申请列表 */
export function getMyReimbursementsApi(): Promise<ReimbursementItem[]> {
  return request.get<ReimbursementItem[]>('/reimbursements/me')
}

/** 提交报销申请 */
export function createReimbursementApi(
  data: ReimbursementCreatePayload,
): Promise<ReimbursementItem> {
  return request.post<ReimbursementItem>('/reimbursements', data)
}

/** 查询待审批的报销申请（HR / 系统管理员） */
export function getPendingReimbursementsApi(): Promise<ReimbursementItem[]> {
  return request.get<ReimbursementItem[]>('/reimbursements/pending')
}

/** 审批报销申请（HR / 系统管理员） */
export function approveReimbursementApi(
  applicationId: number,
  data: ApprovalPayload,
): Promise<ReimbursementItem> {
  return request.post<ReimbursementItem>(
    `/reimbursements/${applicationId}/approve`,
    data,
  )
}
