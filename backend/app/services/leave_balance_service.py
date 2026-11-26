from fastapi import HTTPException
from starlette import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.leave_balance import LeaveBalance
from app.models.user import User
from app.repositories.employee_repository import EmployeeRepository
from app.repositories.leave_balance_repository import leave_balance_repository


class LeaveBalanceService:

    def __init__(self):
        self.employee_repo = EmployeeRepository()

    async def get_my_balance(
        self,
        db: AsyncSession,
        current_user: User,
        year: int,
    ) -> LeaveBalance:
        """查询当前登录员工某年的年假余额"""

        # 1. 登录用户 → 员工档案（一个用户对应一个员工）
        employee = await self.employee_repo.get_by_user_id(
            db, current_user.id
        )
        if employee is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="当前用户没有员工档案",
            )

        # 2. 查该员工该年的年假余额
        balance = await leave_balance_repository.get_by_employee_and_year(
            db, employee.id, year
        )
        if balance is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="该年度的年假余额不存在",
            )

        return balance


# 模块级单例，API 层直接复用
leave_balance_service = LeaveBalanceService()
