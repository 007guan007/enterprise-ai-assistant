from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.models.leave_application import LeaveApplication
from app.models.leave_approval import LeaveApproval
from app.models.user import User
from app.repositories.employee_repository import EmployeeRepository
from app.repositories.leave_application_repository import (
    leave_application_repository,
)
from app.repositories.leave_balance_repository import leave_balance_repository
from app.schemas.leave_application import (
    LeaveApplicationCreate,
    LeaveApprovalRequest,
)


class LeaveApplicationService:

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
        data: LeaveApplicationCreate,
    ) -> LeaveApplication:
        """提交请假申请，初始状态 pending，此时不扣余额"""

        employee = await self._get_current_employee(db, current_user)

        # 日期区间校验（模型上也有 CheckConstraint，这里在边界处提前挡）
        if data.end_date < data.start_date:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="结束日期不能早于开始日期",
            )

        # 天数由后端算：含头含尾（如 3-2 到 3-3 是 2 天）
        days = Decimal((data.end_date - data.start_date).days + 1)

        # 年假在提交时就先校验余额够不够，给员工即时反馈；
        # 真正扣减放到审批通过时
        if data.leave_type == "annual":
            balance = await leave_balance_repository.get_by_employee_and_year(
                db, employee.id, data.start_date.year
            )
            if balance is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="该年度的年假余额不存在，无法申请年假",
                )
            if balance.remaining_days < days:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="年假余额不足",
                )

        application = LeaveApplication(
            employee_id=employee.id,
            leave_type=data.leave_type,
            start_date=data.start_date,
            end_date=data.end_date,
            days=days,
            reason=data.reason,
            status="pending",
        )

        try:
            application = await leave_application_repository.create(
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
    ) -> list[LeaveApplication]:
        """查询当前登录员工的全部请假申请"""

        employee = await self._get_current_employee(db, current_user)
        return await leave_application_repository.get_by_employee_id(
            db, employee.id
        )

    async def get_pending_applications(
        self,
        db: AsyncSession,
    ) -> list[LeaveApplication]:
        """查询所有待审批的请假申请（权限由 API 层依赖控制）"""

        return await leave_application_repository.get_by_status(
            db, "pending"
        )

    async def approve_application(
        self,
        db: AsyncSession,
        current_user: User,
        application_id: int,
        data: LeaveApprovalRequest,
    ) -> LeaveApplication:
        """审批请假：改状态 + 写审批记录 +（年假通过则）扣余额，同一事务"""

        application = await leave_application_repository.get_by_id(
            db, application_id
        )
        if application is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="请假申请不存在",
            )

        # 状态机：只有 pending 能审批，防止重复审批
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
                LeaveApproval(
                    application_id=application.id,
                    approver_id=current_user.id,
                    approval_level=1,
                    result=data.result,
                    comment=data.comment,
                )
            )

            # 3. 通过且是年假，才扣年假余额
            if data.result == "approved" and application.leave_type == "annual":
                balance = (
                    await leave_balance_repository.get_by_employee_and_year(
                        db, application.employee_id, application.start_date.year
                    )
                )
                if balance is None:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="该年度的年假余额不存在，无法扣减",
                    )
                if balance.remaining_days < application.days:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="年假余额不足，无法通过",
                    )
                balance.used_days = balance.used_days + application.days
                balance.remaining_days = (
                    balance.remaining_days - application.days
                )

            # 上面三步任一失败都会抛异常，整体回滚；成功才一起提交
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        return application


# 模块级单例，API 层直接复用
leave_application_service = LeaveApplicationService()
