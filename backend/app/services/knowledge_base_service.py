import asyncio

from fastapi import HTTPException
from starlette import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge_base import KnowledgeBase
from app.models.user import User
from app.rag.vector_store import delete_knowledge_base_vectors
from app.repositories.knowledge_base_repository import knowledge_base_repository
from app.services.document_service import document_service
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate,
    KnowledgeBaseListResponse,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
)


class KnowledgeBaseService:

    async def list_knowledge_bases(
        self,
        db: AsyncSession,
        skip: int = 0,
        limit: int = 20,
    ) -> KnowledgeBaseListResponse:
        """分页查询知识库列表，同时返回总数供前端分页"""

        items = await knowledge_base_repository.get_list(db, skip, limit)
        total = await knowledge_base_repository.count(db)

        return KnowledgeBaseListResponse(
            total=total,
            items=[
                KnowledgeBaseResponse.model_validate(item)
                for item in items
            ],
        )

    async def get_knowledge_base(
        self,
        db: AsyncSession,
        knowledge_base_id: int,
    ) -> KnowledgeBase:
        """查询知识库详情，不存在则返回 404"""

        kb = await knowledge_base_repository.get_by_id(
            db, knowledge_base_id
        )

        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="知识库不存在",
            )

        return kb

    async def create_knowledge_base(
        self,
        db: AsyncSession,
        kb_data: KnowledgeBaseCreate,
        user: User,
    ) -> KnowledgeBase:
        """创建知识库，创建者记为当前登录用户"""

        try:
            kb = KnowledgeBase(
                name=kb_data.name,
                description=kb_data.description,
                created_by=user.id,  # 创建者取自 JWT，不接受前端传入
            )

            kb = await knowledge_base_repository.create(db, kb)
            await db.commit()

            return kb

        except Exception:
            await db.rollback()
            raise

    async def update_knowledge_base(
        self,
        db: AsyncSession,
        knowledge_base_id: int,
        kb_data: KnowledgeBaseUpdate,
    ) -> KnowledgeBase:
        """更新知识库，只修改前端明确提交的字段"""

        kb = await self.get_knowledge_base(db, knowledge_base_id)

        # exclude_unset=True：没传的字段不覆盖原值，支持部分更新
        updates = kb_data.model_dump(exclude_unset=True)
        for field, value in updates.items():
            setattr(kb, field, value)

        try:
            kb = await knowledge_base_repository.update(db, kb)
            await db.commit()

            return kb

        except Exception:
            await db.rollback()
            raise

    async def delete_knowledge_base(
        self,
        db: AsyncSession,
        knowledge_base_id: int,
    ) -> None:
        """删除知识库，其下文档由 ORM 级联删除。

        删库成功后同步清理 Milvus 里属于该库的全部向量，
        避免文档记录没了、向量还留着被检索出来。
        """

        # 用预加载文档的查询，避免异步删除时懒加载报错
        kb = await knowledge_base_repository.get_by_id_with_documents(
            db, knowledge_base_id
        )

        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="知识库不存在",
            )

        try:
            await knowledge_base_repository.delete(db, kb)
            await db.commit()

        except Exception:
            await db.rollback()
            raise

        # 库删成功后再清向量和磁盘文件；都是同步 IO，放线程池避免阻塞事件循环
        await asyncio.to_thread(
            delete_knowledge_base_vectors, knowledge_base_id
        )
        await asyncio.to_thread(
            document_service.delete_knowledge_base_files, knowledge_base_id
        )


knowledge_base_service = KnowledgeBaseService()
