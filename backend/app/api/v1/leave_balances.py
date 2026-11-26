from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.leave_balance import LeaveBalanceResponse
from app.services.leave_balance_service import leave_balance_service

router = APIRouter(prefix="/leave-balances", tags=["年假余额"])


@router.get("/me/{year}", response_model=LeaveBalanceResponse)
async def get_my_leave_balance(
    year: Annotated[int, Path(ge=2000, le=2100, description="年份")],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询当前登录员工某年的年假余额（只能查自己的）"""

    # "谁的余额"由 Token 里的身份决定，前端不传 employee_id
    return await leave_balance_service.get_my_balance(db, current_user, year)
