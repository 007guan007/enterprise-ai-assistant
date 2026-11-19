from fastapi import HTTPException
from starlette import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, verify_password
from app.models.user import User
from app.repositories.user_repository import user_repository
from app.schemas.auth import CurrentUserResponse, RoleInfo, TokenResponse


def _unauthorized(detail: str) -> HTTPException:
    """构造统一的 401 认证失败异常"""

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


class AuthService:

    async def login(
        self,
        db: AsyncSession,
        username: str,
        password: str
    ) -> TokenResponse:
        """校验账号密码并签发 JWT"""

        # 根据用户名查询用户，不信任客户端传入的用户标识
        user = await user_repository.get_by_username(db, username)

        # 用户不存在与密码错误使用相同提示，避免暴露账号是否存在
        if user is None:
            raise _unauthorized("用户名或密码错误")

        # 被禁用的用户不允许登录
        if user.status != "active":
            raise _unauthorized("用户已被禁用")

        # 使用 Argon2id 校验原始密码与数据库哈希
        if not verify_password(password, user.password_hash):
            raise _unauthorized("用户名或密码错误")

        # 验证通过后签发 JWT，Payload 中仅保存用户 ID
        access_token = create_access_token(user.id)

        return TokenResponse(
            access_token=access_token,
            token_type="bearer",
        )

    async def get_current_user_info(
        self,
        db: AsyncSession,
        user: User
    ) -> CurrentUserResponse:
        """组装当前用户及其角色信息，角色从数据库实时查询"""

        roles = await user_repository.get_roles(db, user.id)

        return CurrentUserResponse(
            id=user.id,
            username=user.username,
            status=user.status,
            roles=[RoleInfo.model_validate(role) for role in roles],
        )


auth_service = AuthService()
