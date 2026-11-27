from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import settings

# Argon2id 密码哈希器：盐值由算法自动生成并随哈希一起保存
password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """把明文密码转换为 Argon2id 哈希，供入库使用（明文不落库）"""

    return password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """使用 Argon2id 校验原始密码与数据库哈希是否匹配"""

    try:
        return password_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        # 密码不匹配或哈希格式非法时统一返回 False
        return False


def create_access_token(
    user_id: int,
    expires_delta: timedelta | None = None
) -> str:
    """签发 JWT，Payload 仅包含用户 ID、签发时间和过期时间"""

    now = datetime.now(timezone.utc)
    expire = now + (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    payload = {
        # sub 统一使用字符串，避免不同 JWT 实现之间的类型差异
        "sub": str(user_id),
        "iat": now,
        "exp": expire,
    }

    return jwt.encode(
        payload,
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )


def decode_access_token(token: str) -> dict:
    """验证 JWT 签名与有效期，并返回解析后的 Payload"""

    return jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
