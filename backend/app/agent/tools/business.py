from datetime import date, datetime
from typing import Annotated

from fastapi import HTTPException
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from langgraph.types import interrupt

from app.db.session import AsyncSessionFactory
from app.models.leave_application import LeaveApplication
from app.models.reimbursement_application import ReimbursementApplication
from app.models.user import User
from app.schemas.leave_application import LeaveApplicationCreate
from app.services.leave_application_service import leave_application_service
from app.services.leave_balance_service import leave_balance_service
from app.services.reimbursement_service import reimbursement_service

# 审批状态 → 中文，方便模型直接用自然语言回答“批到哪了”
STATUS_LABELS = {
    "pending": "待审批",
    "approved": "已通过",
    "rejected": "已驳回",
}

# 请假类型 → 中文（未收录的类型原样显示）
LEAVE_TYPE_LABELS = {
    "annual": "年假",
    "sick": "病假",
    "personal": "事假",
    "other": "其他",
}

# 报销类型 → 中文（未收录的类型原样显示）
REIMBURSEMENT_TYPE_LABELS = {
    "travel": "差旅",
    "office": "办公用品",
    "meal": "餐饮",
    "other": "其他",
}


def _label(mapping: dict[str, str], value: str) -> str:
    """按映射表翻译成中文，没收录的返回原值"""

    return mapping.get(value, value)


def _format_leave_record(application: LeaveApplication) -> str:
    """把一条请假申请格式化成一行文本"""

    leave_type = _label(LEAVE_TYPE_LABELS, application.leave_type)
    status = _label(STATUS_LABELS, application.status)

    return (
        f"- {application.start_date} 至 {application.end_date}，"
        f"{leave_type} {application.days} 天，状态：{status}"
    )


def _format_reimbursement_record(
    application: ReimbursementApplication,
) -> str:
    """把一条报销申请格式化成一行文本"""

    reimbursement_type = _label(
        REIMBURSEMENT_TYPE_LABELS, application.reimbursement_type
    )
    status = _label(STATUS_LABELS, application.status)

    return (
        f"- {application.created_at:%Y-%m-%d}，"
        f"{reimbursement_type}，金额 {application.amount} 元，状态：{status}"
    )


@tool
async def query_leave_balance(
    state: Annotated[dict, InjectedState],
    year: Annotated[int | None, "查询年份，不填默认当前年"] = None,
) -> str:
    """查询当前登录员工的年假余额（年度总额、已用、剩余天数）。

    当用户询问自己还剩多少年假、年假余额时调用。
    只能查当前登录者本人，不能查他人。
    """

    # 身份由后端从状态注入，模型无法指定查谁
    user_id = state["user_id"]
    target_year = year if year is not None else datetime.now().year

    # 工具自己开数据库会话（只读），支持模型并行调用多个工具
    async with AsyncSessionFactory() as db:
        try:
            balance = await leave_balance_service.get_my_balance(
                db, User(id=user_id), target_year
            )
        except HTTPException as exc:
            # 没有员工档案 / 该年度无余额：把业务提示交给模型，不冒成异常
            return exc.detail

    return (
        f"{target_year} 年年假：总额 {balance.total_days} 天，"
        f"已用 {balance.used_days} 天，剩余 {balance.remaining_days} 天。"
    )


@tool
async def query_leave_applications(
    state: Annotated[dict, InjectedState],
) -> str:
    """查询当前登录员工的全部请假申请及审批状态。

    当用户询问自己的请假记录、请假审批进度时调用。
    只能查当前登录者本人，不能查他人。
    """

    user_id = state["user_id"]

    async with AsyncSessionFactory() as db:
        try:
            applications = await leave_application_service.get_my_applications(
                db, User(id=user_id)
            )
        except HTTPException as exc:
            return exc.detail

    if not applications:
        return "你目前没有请假申请记录。"

    lines = [_format_leave_record(item) for item in applications]
    return "你的请假记录：\n" + "\n".join(lines)


@tool
async def query_reimbursements(
    state: Annotated[dict, InjectedState],
) -> str:
    """查询当前登录员工的全部报销申请及审批状态。

    当用户询问自己的报销记录、报销进度时调用。
    只能查当前登录者本人，不能查他人。
    """

    user_id = state["user_id"]

    async with AsyncSessionFactory() as db:
        try:
            applications = await reimbursement_service.get_my_applications(
                db, User(id=user_id)
            )
        except HTTPException as exc:
            return exc.detail

    if not applications:
        return "你目前没有报销申请记录。"

    lines = [_format_reimbursement_record(item) for item in applications]
    return "你的报销记录：\n" + "\n".join(lines)


@tool
async def submit_leave_application(
    leave_type: Annotated[
        str,
        "请假类型，必须是 annual(年假)、sick(病假)、personal(事假)、other(其他) 之一",
    ],
    start_date: Annotated[str, "请假开始日期，格式 YYYY-MM-DD"],
    end_date: Annotated[str, "请假结束日期，格式 YYYY-MM-DD"],
    state: Annotated[dict, InjectedState],
    reason: Annotated[str | None, "请假事由，可选"] = None,
) -> str:
    """为当前登录员工提交请假申请（写操作，落库前会暂停等待用户本人确认）。

    当用户明确要求“帮我请假 / 提交请假申请”时调用；
    只能为当前登录用户本人提交，无法替他人提交。
    """

    if leave_type not in LEAVE_TYPE_LABELS:
        return "请假类型无效，仅支持 annual（年假）、sick（病假）、personal（事假）、other（其他）。"

    try:
        parsed_start = date.fromisoformat(start_date)
        parsed_end = date.fromisoformat(end_date)
    except ValueError:
        return "日期格式不正确，请提供 YYYY-MM-DD 格式的开始日期和结束日期。"

    if parsed_end < parsed_start:
        return "结束日期不能早于开始日期，请确认请假日期区间。"

    days = (parsed_end - parsed_start).days + 1
    leave_type_label = _label(LEAVE_TYPE_LABELS, leave_type)
    clean_reason = reason.strip() if reason and reason.strip() else None

    # Human-in-the-Loop：写库前通过 LangGraph interrupt() 暂停图执行，
    # 由前端渲染确认卡片，等待用户明确点击“确认提交”或“取消”后再继续
    decision = interrupt(
        {
            "action": "submit_leave_application",
            "title": "请假申请确认",
            "summary": f"申请 {leave_type_label}（{start_date} 至 {end_date}，共 {days} 天）",
            "payload": {
                "leave_type": leave_type,
                "leave_type_label": leave_type_label,
                "start_date": start_date,
                "end_date": end_date,
                "days": days,
                "reason": clean_reason,
            },
        }
    )

    approved = (
        bool(decision.get("approved"))
        if isinstance(decision, dict)
        else bool(decision)
    )
    if not approved:
        return "用户已取消本次请假申请，未写入系统。"

    # 身份由后端状态注入，复用现有 service（自带年假余额预校验与事务控制）
    user_id = state["user_id"]
    async with AsyncSessionFactory() as db:
        try:
            application = await leave_application_service.create_application(
                db,
                User(id=user_id),
                LeaveApplicationCreate(
                    leave_type=leave_type,
                    start_date=parsed_start,
                    end_date=parsed_end,
                    reason=clean_reason,
                ),
            )
        except HTTPException as exc:
            return f"请假申请提交失败：{exc.detail}"

    return (
        f"请假申请已提交成功！单号：#{application.id}，"
        f"类型：{leave_type_label}，日期：{start_date} 至 {end_date}（共 {application.days} 天），"
        "当前状态：待审批。"
    )


# 业务工具按域组合成一个列表，供图构建时与知识库工具合并
business_tools = [
    query_leave_balance,
    query_leave_applications,
    query_reimbursements,
    submit_leave_application,
]
