import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.repositories.user_repository import user_repository

# auto_error=False：缺失 Token 时由本模块统一返回 401，而不是默认的 403
bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    """构造统一的 401 认证失败异常"""

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """从 Authorization 请求头解析 JWT 并返回当前用户"""

    # 未携带 Bearer Token
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized("未提供有效的认证凭证")

    # 验证 JWT 签名、有效期与必要声明
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise _unauthorized("登录凭证已过期")
    except jwt.InvalidTokenError:
        raise _unauthorized("无效的登录凭证")

    # 提取用户 ID，sub 非法时同样视为无效凭证
    subject = payload.get("sub")
    try:
        user_id = int(subject)
    except (TypeError, ValueError):
        raise _unauthorized("无效的登录凭证")

    # 查询数据库中的真实用户，旧 Token 对应的用户不存在时拒绝访问
    user = await user_repository.get_by_id(db, user_id)
    if user is None:
        raise _unauthorized("用户不存在")

    # 用户被禁用后，已签发的旧 Token 也不允许继续访问
    if user.status != "active":
        raise _unauthorized("用户已被禁用")

    return user


# 允许管理知识库的角色编码：系统管理员和知识库管理员
KNOWLEDGE_MANAGER_ROLES = {"SYSTEM_ADMIN", "KNOWLEDGE_ADMIN"}


async def require_knowledge_admin(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """要求当前用户具备知识库管理权限，否则返回 403。

    知识库的查询对所有登录用户开放，只有增删改接口使用这个依赖。
    """

    # 实时从数据库查角色，禁用/改角色后无需等 Token 过期即生效
    roles = await user_repository.get_roles(db, current_user.id)

    if not any(role.role_code in KNOWLEDGE_MANAGER_ROLES for role in roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限管理知识库",
        )

    return current_user


async def require_system_admin(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """要求当前用户是系统管理员，否则返回 403。

    用于用户管理等只允许系统管理员操作的动作。
    """

    roles = await user_repository.get_roles(db, current_user.id)

    if not any(role.role_code == "SYSTEM_ADMIN" for role in roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限执行该操作",
        )

    return current_user


# 可审批请假/报销的角色编码：系统管理员和人事专员
HR_MANAGER_ROLES = {"SYSTEM_ADMIN", "HR"}


async def require_hr_or_admin(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> User:
    """要求当前用户是系统管理员或人事专员，否则返回 403。

    用于请假、报销的待审批列表和审批动作。
    """

    roles = await user_repository.get_roles(db, current_user.id)

    if not any(role.role_code in HR_MANAGER_ROLES for role in roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="无权限审批请假或报销申请",
        )

    return current_user
