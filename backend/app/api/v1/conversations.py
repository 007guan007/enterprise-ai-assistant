from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.conversation import (
    ConversationDetailResponse,
    ConversationListResponse,
)
from app.services.conversation_service import conversation_service

router = APIRouter(prefix="/conversations", tags=["对话历史"])


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    skip: Annotated[int, Query(ge=0, description="跳过条数")] = 0,
    limit: Annotated[int, Query(ge=1, le=100, description="每页条数")] = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """分页查询自己的历史会话，最近活跃的在前（登录用户，只能看自己的）"""

    return await conversation_service.list_conversations(
        db, current_user, skip, limit
    )


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation_detail(
    conversation_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询会话详情及全部消息；不是自己的会话一律 404（登录用户）"""

    return await conversation_service.get_conversation_detail(
        db, current_user, conversation_id
    )
