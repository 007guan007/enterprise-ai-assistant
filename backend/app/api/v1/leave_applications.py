from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_hr_or_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.leave_application import (
    LeaveApplicationCreate,
    LeaveApplicationResponse,
    LeaveApprovalRequest,
)
from app.services.leave_application_service import leave_application_service

router = APIRouter(prefix="/leave-applications", tags=["请假管理"])


@router.post(
    "",
    response_model=LeaveApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_application(
    data: LeaveApplicationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """提交请假申请（登录员工，给自己提交）"""

    return await leave_application_service.create_application(
        db, current_user, data
    )


@router.get("/me", response_model=list[LeaveApplicationResponse])
async def get_my_applications(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询自己的请假申请列表"""

    return await leave_application_service.get_my_applications(
        db, current_user
    )


@router.get("/pending", response_model=list[LeaveApplicationResponse])
async def get_pending_applications(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_hr_or_admin),
):
    """查询待审批的请假申请（系统管理员或人事专员）"""

    return await leave_application_service.get_pending_applications(db)


@router.post(
    "/{application_id}/approve",
    response_model=LeaveApplicationResponse,
)
async def approve_application(
    application_id: int,
    data: LeaveApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_hr_or_admin),
):
    """审批请假申请（系统管理员或人事专员）"""

    return await leave_application_service.approve_application(
        db, current_user, application_id, data
    )
