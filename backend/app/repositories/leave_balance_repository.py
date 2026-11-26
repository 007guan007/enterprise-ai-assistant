from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.leave_balance import LeaveBalance


class LeaveBalanceRepository:

    async def get_by_employee_and_year(
        self,
        db: AsyncSession,
        employee_id: int,
        year: int,
    ) -> LeaveBalance | None:
        """按员工和年份查询该年的年假余额"""

        # (employee_id, year) 上有唯一约束，最多一条，用 scalar_one_or_none
        stmt = select(LeaveBalance).where(
            LeaveBalance.employee_id == employee_id,
            LeaveBalance.year == year,
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()


# 模块级单例，service 直接复用
leave_balance_repository = LeaveBalanceRepository()
