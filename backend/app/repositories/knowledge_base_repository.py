from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.knowledge_base import KnowledgeBase


class KnowledgeBaseRepository:

    async def get_by_id(
        self,
        db: AsyncSession,
        knowledge_base_id: int
    ) -> KnowledgeBase | None:
        """根据 ID 查询知识库"""

        stmt = select(KnowledgeBase).where(
            KnowledgeBase.id == knowledge_base_id
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id_with_documents(
        self,
        db: AsyncSession,
        knowledge_base_id: int
    ) -> KnowledgeBase | None:
        """查询知识库并预加载其文档。

        删除知识库时要用：ORM 级联删除需要先拿到子文档集合，
        异步 session 下不能临时懒加载，否则会报 MissingGreenlet。
        """

        stmt = (
            select(KnowledgeBase)
            .options(selectinload(KnowledgeBase.documents))
            .where(KnowledgeBase.id == knowledge_base_id)
        )

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_list(
        self,
        db: AsyncSession,
        skip: int = 0,
        limit: int = 20
    ) -> list[KnowledgeBase]:
        """分页查询知识库列表，新建的排在前面"""

        stmt = (
            select(KnowledgeBase)
            .offset(skip)
            .limit(limit)
            .order_by(KnowledgeBase.id.desc())
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def count(self, db: AsyncSession) -> int:
        """统计知识库总数，供分页使用"""

        stmt = select(func.count()).select_from(KnowledgeBase)

        result = await db.execute(stmt)
        return result.scalar_one()

    async def create(
        self,
        db: AsyncSession,
        knowledge_base: KnowledgeBase
    ) -> KnowledgeBase:
        """新增知识库"""

        db.add(knowledge_base)
        await db.flush()
        await db.refresh(knowledge_base)

        return knowledge_base

    async def update(
        self,
        db: AsyncSession,
        knowledge_base: KnowledgeBase
    ) -> KnowledgeBase:
        """更新知识库（字段已由调用方修改）"""

        await db.flush()
        await db.refresh(knowledge_base)

        return knowledge_base

    async def delete(
        self,
        db: AsyncSession,
        knowledge_base: KnowledgeBase
    ) -> None:
        """删除知识库，关联文档由 ORM 级联删除"""

        await db.delete(knowledge_base)
        await db.flush()


knowledge_base_repository = KnowledgeBaseRepository()
