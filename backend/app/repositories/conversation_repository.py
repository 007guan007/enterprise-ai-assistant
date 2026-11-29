from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation


class ConversationRepository:

    async def create(
        self,
        db: AsyncSession,
        conversation: Conversation,
    ) -> Conversation:
        """新建会话"""

        db.add(conversation)
        await db.flush()
        await db.refresh(conversation)

        return conversation

    async def get_by_id_for_user(
        self,
        db: AsyncSession,
        conversation_id: int,
        user_id: int,
    ) -> Conversation | None:
        """按 ID + 所属用户查询会话。

        查询条件带上 user_id：既取会话又做归属校验，
        查不到就是「不存在或不属于当前用户」，上层统一按无权处理。
        """

        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        db: AsyncSession,
        user_id: int,
        skip: int = 0,
        limit: int = 20,
    ) -> list[Conversation]:
        """分页查询某用户的会话，最近活跃的排在前面"""

        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc())
            .offset(skip)
            .limit(limit)
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def count_by_user(
        self,
        db: AsyncSession,
        user_id: int,
    ) -> int:
        """统计某用户的会话总数，供分页使用"""

        stmt = (
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.user_id == user_id)
        )

        result = await db.execute(stmt)
        return result.scalar_one()

    async def touch(
        self,
        db: AsyncSession,
        conversation: Conversation,
    ) -> None:
        """刷新会话最后活跃时间，让它在列表里排到最前"""

        conversation.updated_at = datetime.now(timezone.utc)
        await db.flush()

conversation_repository = ConversationRepository()
