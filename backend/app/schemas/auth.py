from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    """登录请求参数"""

    username: Annotated[
        str, Field(min_length=1, max_length=50, description="登录用户名")
    ]

    password: Annotated[
        str, Field(min_length=1, max_length=128, description="登录密码")
    ]


class TokenResponse(BaseModel):
    """登录成功后返回的 JWT 信息"""

    access_token: str
    token_type: str = "bearer"


class RoleInfo(BaseModel):
    """用户角色信息，不包含任何敏感字段"""

    model_config = ConfigDict(from_attributes=True)

    role_name: str
    role_code: str


class CurrentUserResponse(BaseModel):
    """当前登录用户信息，不返回密码及密码哈希"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    status: str
    roles: list[RoleInfo] = []
