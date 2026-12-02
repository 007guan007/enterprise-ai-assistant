"""认证与安全单元测试：Argon2id 密码哈希 + JWT 签发与过期/篡改校验。"""

from datetime import timedelta

import jwt
import pytest

from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_argon2id_hash_and_verify():
    """同一明文每次加盐哈希结果不同，正确密码通过、错误密码与非法哈希返回 False"""

    raw = "Passw0rd@2026"
    h1 = hash_password(raw)
    h2 = hash_password(raw)

    assert h1 != raw
    assert h1 != h2  # Argon2id 自动生成随机盐
    assert verify_password(raw, h1) is True
    assert verify_password("wrong-password", h1) is False
    assert verify_password(raw, "not-a-valid-hash") is False


def test_jwt_create_and_decode():
    """正常签发的 JWT 可解析出字符串形式的 sub 用户 ID"""

    token = create_access_token(user_id=42)
    payload = decode_access_token(token)

    assert payload["sub"] == "42"
    assert "exp" in payload


def test_jwt_expired_raises():
    """已过期的 Token 解码时必须抛出 ExpiredSignatureError"""

    expired_token = create_access_token(
        user_id=42, expires_delta=timedelta(seconds=-10)
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(expired_token)


def test_jwt_tampered_raises():
    """被篡改签名的 Token 解码时必须抛出 InvalidTokenError"""

    token = create_access_token(user_id=42)
    tampered = token[:-4] + "xxxx"

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(tampered)
