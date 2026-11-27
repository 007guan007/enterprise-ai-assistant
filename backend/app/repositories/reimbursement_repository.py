from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.reimbursement_application import ReimbursementApplication


class ReimbursementRepository:

    async def create(
        self,
        db: AsyncSession,
        application: ReimbursementApplication,
    ) -> ReimbursementApplication:
        """新增报销申请"""

        db.add(application)
        await db.flush()
        await db.refresh(application)

        return application

    async def get_by_id(
        self,
        db: AsyncSession,
        application_id: int,
    ) -> ReimbursementApplication | None:
        """按 ID 查询报销申请"""

        stmt = select(ReimbursementApplication).where(
            ReimbursementApplication.id == application_id
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_employee_id(
        self,
        db: AsyncSession,
        employee_id: int,
    ) -> list[ReimbursementApplication]:
        """查询某员工的所有报销申请，新的在前"""

        stmt = (
            select(ReimbursementApplication)
            .where(ReimbursementApplication.employee_id == employee_id)
            .order_by(ReimbursementApplication.id.desc())
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_by_status(
        self,
        db: AsyncSession,
        status: str,
    ) -> list[ReimbursementApplication]:
        """按状态查询报销申请，新的在前"""

        stmt = (
            select(ReimbursementApplication)
            .where(ReimbursementApplication.status == status)
            .order_by(ReimbursementApplication.id.desc())
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())


# 模块级单例，service 直接复用
reimbursement_repository = ReimbursementRepository()
