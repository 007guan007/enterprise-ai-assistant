import asyncio

from fastapi import HTTPException
from starlette import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.embedding import get_embedding_model
from app.rag.splitter import HEADER_LEVELS
from app.rag.vector_store import search_chunks
from app.repositories.knowledge_base_repository import knowledge_base_repository
from app.schemas.search import SearchResponse, SearchResultItem


class SearchService:

    async def search(
        self,
        db: AsyncSession,
        knowledge_base_id: int,
        query: str,
        top_k: int,
    ) -> SearchResponse:
        """在指定知识库内做语义检索，返回最相关的前 top_k 个文本块。

        只是"找相关片段"，不生成答案；生成答案留给后面的 RAG 问答。
        """

        # 知识库不存在时直接 404，避免"库都没了还返回空结果"的误导
        kb = await knowledge_base_repository.get_by_id(
            db, knowledge_base_id
        )
        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="知识库不存在",
            )

        # 问题向量化是同步 HTTP 调用，放线程池避免阻塞事件循环
        query_vector = await asyncio.to_thread(
            get_embedding_model().embed_query, query
        )

        # Milvus 检索同样是同步 SDK 调用
        hits = await asyncio.to_thread(
            search_chunks, query_vector, knowledge_base_id, top_k
        )

        return SearchResponse(
            query=query,
            total=len(hits),
            results=[self._to_result_item(hit) for hit in hits],
        )

    def _to_result_item(self, hit: dict) -> SearchResultItem:
        """把 Milvus 的命中结构映射成对外的响应结构。

        Milvus 原始结构是 {"id", "distance", "entity": {...}}，
        不能直接返回给前端，这里拆成干净字段，并保留溯源信息。
        """

        entity = hit["entity"]
        metadata = entity.get("metadata") or {}

        return SearchResultItem(
            text=entity["text"],
            score=hit["distance"],  # COSINE 下越大越相似
            doc_id=entity["doc_id"],
            filename=metadata.get("filename"),
            page=metadata.get("page"),
            # 标题层级混在 metadata 里，单独拎出来方便前端展示来源章节
            headers={
                key: value
                for key, value in metadata.items()
                if key in HEADER_LEVELS
            },
        )


search_service = SearchService()
