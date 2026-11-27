from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.auth import RoleInfo


# 新增用户时，前端需要提交的数据
class UserCreate(BaseModel):
    username: Annotated[
        str, Field(min_length=1, max_length=50, description="登录用户名")
    ]

    password: Annotated[
        str, Field(min_length=8, max_length=128, description="登录密码，至少 8 位")
    ]

    role_codes: Annotated[
        list[str], Field(min_length=1, description="角色编码列表，至少一个")
    ]


# 修改用户启用/禁用状态
class UserStatusUpdate(BaseModel):
    status: Annotated[
        str,
        Field(
            pattern="^(active|disabled)$",
            description="active 启用 / disabled 禁用",
        ),
    ]


# 修改用户角色（整体替换）
class UserRolesUpdate(BaseModel):
    role_codes: Annotated[
        list[str], Field(min_length=1, description="角色编码列表，至少一个")
    ]


# 返回用户信息，不包含密码哈希
class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    status: str
    created_at: datetime
    roles: list[RoleInfo] = []
