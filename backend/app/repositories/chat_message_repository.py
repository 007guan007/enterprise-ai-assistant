from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat_message import ChatMessage


class ChatMessageRepository:

    async def create(
        self,
        db: AsyncSession,
        message: ChatMessage,
    ) -> ChatMessage:
        """追加一条对话消息"""

        db.add(message)
        await db.flush()
        await db.refresh(message)

        return message

    async def list_by_conversation(
        self,
        db: AsyncSession,
        conversation_id: int,
    ) -> list[ChatMessage]:
        """查询某个会话的全部消息，按时间从早到晚（对话的阅读顺序）"""

        stmt = (
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation_id)
            .order_by(ChatMessage.created_at, ChatMessage.id)
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())


chat_message_repository = ChatMessageRepository()
