from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.models.reimbursement_application import ReimbursementApplication
from app.models.reimbursement_approval import ReimbursementApproval
from app.models.user import User
from app.repositories.employee_repository import EmployeeRepository
from app.repositories.reimbursement_repository import reimbursement_repository
from app.schemas.reimbursement import (
    ReimbursementApplicationCreate,
    ReimbursementApprovalRequest,
)


class ReimbursementService:

    def __init__(self):
        self.employee_repo = EmployeeRepository()

    async def _get_current_employee(
        self, db: AsyncSession, current_user: User
    ):
        """登录用户 → 员工档案，查不到则 404"""

        employee = await self.employee_repo.get_by_user_id(
            db, current_user.id
        )
        if employee is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="当前用户没有员工档案",
            )
        return employee

    async def create_application(
        self,
        db: AsyncSession,
        current_user: User,
        data: ReimbursementApplicationCreate,
    ) -> ReimbursementApplication:
        """提交报销申请，初始状态 pending。金额>0 已由 schema 和表约束保证"""

        employee = await self._get_current_employee(db, current_user)

        application = ReimbursementApplication(
            employee_id=employee.id,
            reimbursement_type=data.reimbursement_type,
            amount=data.amount,
            description=data.description,
            status="pending",
        )

        try:
            application = await reimbursement_repository.create(
                db, application
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        return application

    async def get_my_applications(
        self,
        db: AsyncSession,
        current_user: User,
    ) -> list[ReimbursementApplication]:
        """查询当前登录员工的全部报销申请"""

        employee = await self._get_current_employee(db, current_user)
        return await reimbursement_repository.get_by_employee_id(
            db, employee.id
        )

    async def get_pending_applications(
        self,
        db: AsyncSession,
    ) -> list[ReimbursementApplication]:
        """查询所有待审批的报销申请（权限由 API 层依赖控制）"""

        return await reimbursement_repository.get_by_status(db, "pending")

    async def approve_application(
        self,
        db: AsyncSession,
        current_user: User,
        application_id: int,
        data: ReimbursementApprovalRequest,
    ) -> ReimbursementApplication:
        """审批报销：改状态 + 写审批记录，同一事务（报销不涉及余额扣减）"""

        application = await reimbursement_repository.get_by_id(
            db, application_id
        )
        if application is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="报销申请不存在",
            )

        # 状态机：只有 pending 能审批
        if application.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="该申请已处理，不能重复审批",
            )

        try:
            # 1. 更新申请状态
            application.status = data.result

            # 2. 写入审批记录（单级审批，level=1）
            db.add(
                ReimbursementApproval(
                    application_id=application.id,
                    approver_id=current_user.id,
                    approval_level=1,
                    result=data.result,
                    comment=data.comment,
                )
            )

            await db.commit()
        except Exception:
            await db.rollback()
            raise

        return application


# 模块级单例，API 层直接复用
reimbursement_service = ReimbursementService()
