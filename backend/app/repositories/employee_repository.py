
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.employee import Employee


class EmployeeRepository:

    async def get_by_id(
        self,
        db: AsyncSession,
        employee_id: int
    ) -> Employee | None:
        """根据员工 ID 查询员工，并加载所属部门"""

        stmt = (
            select(Employee)
            .options(selectinload(Employee.department))
            .where(Employee.id == employee_id)
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_employee_no(
        self,
        db: AsyncSession,
        employee_no: str
    ) -> Employee | None:
        """根据员工编号查询员工"""

        stmt = select(Employee).where(
            Employee.employee_no == employee_no
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_user_id(
        self,
        db: AsyncSession,
        user_id: int
    ) -> Employee | None:
        """根据用户 ID 查询员工"""

        stmt = select(Employee).where(
            Employee.user_id == user_id
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_list(
        self,
        db: AsyncSession,
        skip: int = 0,
        limit: int = 20
    ) -> list[Employee]:
        """分页查询员工列表"""

        stmt = (
            select(Employee)
            .options(selectinload(Employee.department))
            .offset(skip)
            .limit(limit)
            .order_by(Employee.id)
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        db: AsyncSession,
        employee: Employee
    ) -> Employee:
        """新增员工"""

        db.add(employee)
        await db.flush()
        await db.refresh(employee)

        return employee

    async def update(
        self,
        db: AsyncSession,
        employee: Employee
    ) -> Employee:
        """更新员工"""

        await db.flush()
        await db.refresh(employee)

        return employee

    async def delete(
        self,
        db: AsyncSession,
        employee: Employee
    ) -> None:
        """删除员工"""

        await db.delete(employee)
        await db.flush()
