from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# 知识库名称：1-100 字，创建和更新共用同一套约束
KnowledgeBaseName = Annotated[
    str, StringConstraints(min_length=1, max_length=100)
]


class KnowledgeBaseCreate(BaseModel):
    """创建知识库时前端提交的数据"""

    name: KnowledgeBaseName = Field(description="知识库名称")

    description: str | None = Field(
        default=None,
        description="知识库描述"
    )


class KnowledgeBaseUpdate(BaseModel):
    """更新知识库时前端提交的数据，字段可选，只更新传了的字段"""

    name: KnowledgeBaseName | None = Field(
        default=None,
        description="知识库名称"
    )

    description: str | None = Field(
        default=None,
        description="知识库描述"
    )


class KnowledgeBaseResponse(BaseModel):
    """返回知识库信息时的数据结构"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str | None = None
    created_by: int  # 创建者用户 ID
    created_at: datetime


class KnowledgeBaseListResponse(BaseModel):
    """知识库分页列表"""

    total: int  # 总记录数，前端据此计算分页
    items: list[KnowledgeBaseResponse]
