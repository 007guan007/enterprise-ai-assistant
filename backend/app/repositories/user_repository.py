from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.role import Role
from app.models.user import User
from app.models.user_role import UserRole


class UserRepository:

    async def get_by_username(
        self,
        db: AsyncSession,
        username: str
    ) -> User | None:
        """根据用户名查询用户"""

        stmt = select(User).where(User.username == username)

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(
        self,
        db: AsyncSession,
        user_id: int
    ) -> User | None:
        """根据用户 ID 查询用户"""

        stmt = select(User).where(User.id == user_id)

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_roles(
        self,
        db: AsyncSession,
        user_id: int
    ) -> list[Role]:
        """查询用户拥有的角色列表"""

        stmt = (
            select(Role)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user_id)
            .order_by(Role.id)
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())


user_repository = UserRepository()
