from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ChatMessageResponse(BaseModel):
    """单条对话消息：user 是用户说的，assistant 是助手回应的"""

    model_config = ConfigDict(from_attributes=True)

    role: str      # user / assistant
    content: str
    created_at: datetime


class ConversationResponse(BaseModel):
    """会话概要：用于历史对话列表，不携带具体消息"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    """会话列表：分页返回，total 供前端算总页数（NFR-004）"""

    total: int
    items: list[ConversationResponse]


class ConversationDetailResponse(BaseModel):
    """会话详情：会话信息 + 按时间排好的全部消息"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str | None
    created_at: datetime
    updated_at: datetime
    messages: list[ChatMessageResponse]
