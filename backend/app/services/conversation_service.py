from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.models.user import User
from app.repositories.chat_message_repository import chat_message_repository
from app.repositories.conversation_repository import conversation_repository
from app.schemas.conversation import (
    ChatMessageResponse,
    ConversationDetailResponse,
    ConversationListResponse,
    ConversationResponse,
)


class ConversationService:

    async def list_conversations(
        self,
        db: AsyncSession,
        current_user: User,
        skip: int = 0,
        limit: int = 20,
    ) -> ConversationListResponse:
        """分页查询当前用户的历史会话，最近活跃的在前面"""

        items = await conversation_repository.list_by_user(
            db, current_user.id, skip, limit
        )
        total = await conversation_repository.count_by_user(
            db, current_user.id
        )

        return ConversationListResponse(
            total=total,
            items=[
                ConversationResponse.model_validate(item)
                for item in items
            ],
        )

    async def get_conversation_detail(
        self,
        db: AsyncSession,
        current_user: User,
        conversation_id: int,
    ) -> ConversationDetailResponse:
        """查询会话详情及全部消息。

        会话不存在或不属于当前用户时统一返回 404，不暴露「存在但无权」。
        """

        conversation = await conversation_repository.get_by_id_for_user(
            db, conversation_id, current_user.id
        )
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="对话不存在",
            )

        # 单独查消息，避免在异步会话里触发关系懒加载
        messages = await chat_message_repository.list_by_conversation(
            db, conversation_id
        )

        return ConversationDetailResponse(
            id=conversation.id,
            title=conversation.title,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            messages=[
                ChatMessageResponse.model_validate(message)
                for message in messages
            ],
        )


# 模块级单例，API 层直接复用
conversation_service = ConversationService()
