
from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.employee_service import employee_service
from app.schemas.employee import EmployeeCreate, EmployeeResponse

router = APIRouter(prefix="/employees", tags=["员工管理"])


@router.get(
    "/{employee_id}",
    response_model=EmployeeResponse
)
async def get_employee(
    employee_id: int,
    db: AsyncSession = Depends(get_db)
):
    """查询员工"""

    employee = await employee_service.get_employee(
        db, employee_id
    )

    return employee


@router.post(
    "",
    response_model=EmployeeResponse,
    status_code=status.HTTP_201_CREATED
)
async def create_employee(
    employee_data: EmployeeCreate,
    db: AsyncSession = Depends(get_db)
):
    """新增员工"""

    employee = await employee_service.create_employee(
        db, employee_data
    )

    return employee
