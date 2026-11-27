from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_hr_or_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.reimbursement import (
    ReimbursementApplicationCreate,
    ReimbursementApplicationResponse,
    ReimbursementApprovalRequest,
)
from app.services.reimbursement_service import reimbursement_service

router = APIRouter(prefix="/reimbursements", tags=["报销管理"])


@router.post(
    "",
    response_model=ReimbursementApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_application(
    data: ReimbursementApplicationCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """提交报销申请（登录员工，给本人提交）"""

    return await reimbursement_service.create_application(
        db, current_user, data
    )


@router.get("/me", response_model=list[ReimbursementApplicationResponse])
async def get_my_applications(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询自己的报销申请列表"""

    return await reimbursement_service.get_my_applications(db, current_user)


@router.get("/pending", response_model=list[ReimbursementApplicationResponse])
async def get_pending_applications(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_hr_or_admin),
):
    """查询待审批的报销申请（系统管理员或人事专员）"""

    return await reimbursement_service.get_pending_applications(db)


@router.post(
    "/{application_id}/approve",
    response_model=ReimbursementApplicationResponse,
)
async def approve_application(
    application_id: int,
    data: ReimbursementApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_hr_or_admin),
):
    """审批报销申请（系统管理员或人事专员）"""

    return await reimbursement_service.approve_application(
        db, current_user, application_id, data
    )
