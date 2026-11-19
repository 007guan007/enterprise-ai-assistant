
from fastapi import HTTPException
from starlette import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.employee import Employee
from app.repositories.employee_repository import EmployeeRepository
from app.schemas.employee import EmployeeCreate

class EmployeeService:

    def __init__(self):
        self.employee_repo = EmployeeRepository()

    async def get_employee(
        self,
        db: AsyncSession,
        employee_id: int
    ) -> Employee:
        """查询员工"""

        employee = await self.employee_repo.get_by_id(
            db, employee_id
        )

        # 判断员工是否存在
        if employee is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="员工不存在"
            )

        return employee

    async def create_employee(
            self,
            db: AsyncSession,
            employee_data: EmployeeCreate
    ) -> Employee:
        """新增员工"""

        try:
            # 将 Pydantic Schema 转换为 ORM 对象
            employee = Employee(**employee_data.model_dump())

            # 调用 Repository 新增员工
            employee = await self.employee_repo.create(
                db, employee
            )

            # 提交事务
            await db.commit()

            # 返回新增员工
            return employee

        except Exception:
            await db.rollback()
            raise

employee_service = EmployeeService()
