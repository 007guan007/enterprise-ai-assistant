from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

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

    async def get_all(
        self,
        db: AsyncSession
    ) -> list[User]:
        """查询所有用户，预加载角色（异步下不能懒加载关系）"""

        stmt = (
            select(User)
            .options(selectinload(User.roles))
            .order_by(User.id)
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id_with_roles(
        self,
        db: AsyncSession,
        user_id: int
    ) -> User | None:
        """按 ID 查询用户并预加载角色"""

        stmt = (
            select(User)
            .options(selectinload(User.roles))
            .where(User.id == user_id)
            # 同一会话里先读后改再读时，用库里的最新关联覆盖内存缓存，
            # 否则 selectinload 会复用已加载的旧角色
            .execution_options(populate_existing=True)
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        db: AsyncSession,
        user: User
    ) -> User:
        """新增用户"""

        db.add(user)
        await db.flush()
        await db.refresh(user)

        return user

    async def get_roles_by_codes(
        self,
        db: AsyncSession,
        role_codes: list[str]
    ) -> list[Role]:
        """按角色编码批量查询角色"""

        stmt = (
            select(Role)
            .where(Role.role_code.in_(role_codes))
            .order_by(Role.id)
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def replace_roles(
        self,
        db: AsyncSession,
        user_id: int,
        role_ids: list[int]
    ) -> None:
        """替换用户的角色关联：先清空旧关联，再批量写入新关联"""

        await db.execute(
            delete(UserRole).where(UserRole.user_id == user_id)
        )

        db.add_all(
            [
                UserRole(user_id=user_id, role_id=role_id)
                for role_id in role_ids
            ]
        )


user_repository = UserRepository()
