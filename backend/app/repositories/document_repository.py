from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document


class DocumentRepository:

    async def get_by_id(
        self,
        db: AsyncSession,
        document_id: int
    ) -> Document | None:
        """根据 ID 查询文档"""

        stmt = select(Document).where(Document.id == document_id)

        result = await db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_list_by_knowledge_base(
        self,
        db: AsyncSession,
        knowledge_base_id: int,
        skip: int = 0,
        limit: int = 20
    ) -> list[Document]:
        """按知识库分页查询文档，新上传的排在前面"""

        stmt = (
            select(Document)
            .where(Document.knowledge_base_id == knowledge_base_id)
            .offset(skip)
            .limit(limit)
            .order_by(Document.id.desc())
        )

        result = await db.execute(stmt)
        return list(result.scalars().all())

    async def count_by_knowledge_base(
        self,
        db: AsyncSession,
        knowledge_base_id: int
    ) -> int:
        """统计某个知识库下的文档总数，供分页使用"""

        stmt = (
            select(func.count())
            .select_from(Document)
            .where(Document.knowledge_base_id == knowledge_base_id)
        )

        result = await db.execute(stmt)
        return result.scalar_one()

    async def create(
        self,
        db: AsyncSession,
        document: Document
    ) -> Document:
        """新增文档记录"""

        db.add(document)
        await db.flush()
        await db.refresh(document)

        return document

    async def delete(
        self,
        db: AsyncSession,
        document: Document
    ) -> None:
        """删除文档记录"""

        await db.delete(document)
        await db.flush()


document_repository = DocumentRepository()
