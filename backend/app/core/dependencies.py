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
