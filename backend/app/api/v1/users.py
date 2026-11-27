from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_system_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import (
    UserCreate,
    UserResponse,
    UserRolesUpdate,
    UserStatusUpdate,
)
from app.services.user_service import user_service

router = APIRouter(prefix="/users", tags=["用户管理"])


@router.get("", response_model=list[UserResponse])
async def list_users(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_system_admin),
):
    """查询用户列表（仅系统管理员）"""

    return await user_service.list_users(db)


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_system_admin),
):
    """查询用户详情（仅系统管理员）"""

    return await user_service.get_user(db, user_id)


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_user(
    data: UserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_system_admin),
):
    """创建用户（仅系统管理员）"""

    return await user_service.create_user(db, data)


@router.patch("/{user_id}/status", response_model=UserResponse)
async def update_user_status(
    user_id: int,
    data: UserStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_system_admin),
):
    """启用或禁用用户（仅系统管理员）"""

    return await user_service.update_status(db, current_user, user_id, data)


@router.put("/{user_id}/roles", response_model=UserResponse)
async def update_user_roles(
    user_id: int,
    data: UserRolesUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_system_admin),
):
    """修改用户角色（仅系统管理员）"""

    return await user_service.update_roles(db, user_id, data)
