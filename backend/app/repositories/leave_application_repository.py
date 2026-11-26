from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.leave_application import LeaveApplication


class LeaveApplicationRepository:

    async def create(
        self,
        db: AsyncSession,
        application: LeaveApplication,
    ) -> LeaveApplication:
        """新增请假申请"""

        db.add(application)
        await db.flush()
        await db.refresh(application)

        return application

    async def get_by_id(
        self,
        db: AsyncSession,
        application_id: int,
    ) -> LeaveApplication | None:
        """按 ID 查询请假申请"""

        stmt = select(LeaveApplication).where(
            LeaveApplication.id == application_id
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_employee_id(
        self,
        db: AsyncSession,
        employee_id: int,
    ) -> list[LeaveApplication]:
        """查询某员工的所有请假申请，新的在前"""

        stmt = (
            select(LeaveApplication)
            .where(LeaveApplication.employee_id == employee_id)
            .order_by(LeaveApplication.id.desc())
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_by_status(
        self,
        db: AsyncSession,
        status: str,
    ) -> list[LeaveApplication]:
        """按状态查询请假申请，新的在前"""

        stmt = (
            select(LeaveApplication)
            .where(LeaveApplication.status == status)
            .order_by(LeaveApplication.id.desc())
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())


# 模块级单例，service 直接复用
leave_application_repository = LeaveApplicationRepository()
