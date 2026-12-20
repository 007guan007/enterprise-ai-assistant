from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.core.redis import invalidate_user_auth_cache
from app.core.security import hash_password
from app.models.user import User
from app.repositories.user_repository import user_repository
from app.schemas.user import UserCreate, UserRolesUpdate, UserStatusUpdate


class UserService:

    async def _get_user(
        self,
        db: AsyncSession,
        user_id: int,
    ) -> User:
        """按 ID 查用户（含角色），不存在则 404"""

        user = await user_repository.get_by_id_with_roles(db, user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="用户不存在",
            )
        return user

    async def _resolve_roles(
        self,
        db: AsyncSession,
        role_codes: list[str],
    ):
        """按角色编码查角色，存在非法编码时报 400"""

        unique_codes = set(role_codes)
        roles = await user_repository.get_roles_by_codes(
            db, list(unique_codes)
        )

        # 去重后的数量对不上，说明有角色编码在库里不存在
        if len(roles) != len(unique_codes):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="存在无效的角色编码",
            )

        return roles

    async def list_users(self, db: AsyncSession) -> list[User]:
        """查询全部用户（角色已预加载）"""

        return await user_repository.get_all(db)

    async def get_user(self, db: AsyncSession, user_id: int) -> User:
        """查询单个用户"""

        return await self._get_user(db, user_id)

    async def create_user(
        self,
        db: AsyncSession,
        data: UserCreate,
    ) -> User:
        """创建用户：明文密码哈希后入库，再写入角色关联"""

        # 用户名唯一，先查重
        if await user_repository.get_by_username(db, data.username) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="用户名已存在",
            )

        roles = await self._resolve_roles(db, data.role_codes)

        # 明文密码只在这里转成哈希，随后丢弃
        user = User(
            username=data.username,
            password_hash=hash_password(data.password),
            status="active",
        )

        try:
            user = await user_repository.create(db, user)
            await user_repository.replace_roles(
                db, user.id, [role.id for role in roles]
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        # 重新查回带角色的用户，供响应模型序列化
        return await user_repository.get_by_id_with_roles(db, user.id)

    async def update_status(
        self,
        db: AsyncSession,
        current_user: User,
        user_id: int,
        data: UserStatusUpdate,
    ) -> User:
        """启用或禁用用户，禁止禁用当前登录账号"""

        user = await self._get_user(db, user_id)

        if user.id == current_user.id and data.status == "disabled":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="不能禁用当前登录的账号",
            )

        try:
            user.status = data.status
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        # 先提交数据库再删缓存（Cache-Aside），禁用账号下一次请求立刻 401 生效
        await invalidate_user_auth_cache(user.id)

        return user

    async def update_roles(
        self,
        db: AsyncSession,
        user_id: int,
        data: UserRolesUpdate,
    ) -> User:
        """整体替换用户角色"""

        user = await self._get_user(db, user_id)
        roles = await self._resolve_roles(db, data.role_codes)

        try:
            await user_repository.replace_roles(
                db, user.id, [role.id for role in roles]
            )
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        # 角色变更后主动删缓存，权限回收/升级无需等待 TTL 过期
        await invalidate_user_auth_cache(user.id)

        # 关联是通过 SQL 直接改的，内存里的关系不会自动刷新，重新查回
        return await user_repository.get_by_id_with_roles(db, user.id)


# 模块级单例，API 层直接复用
user_service = UserService()
