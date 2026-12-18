import asyncio

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.core.config import settings
from app.rag.embedding import get_embedding_model
from app.rag.hybrid import bm25_search, normalize_dense_hits, rrf_fuse
from app.rag.rerank import rerank_candidates
from app.rag.splitter import HEADER_LEVELS
from app.rag.vector_store import list_knowledge_base_chunks, search_chunks
from app.repositories.knowledge_base_repository import knowledge_base_repository
from app.schemas.search import SearchResponse, SearchResultItem


class SearchService:

    async def search(
        self,
        db: AsyncSession,
        knowledge_base_id: int,
        query: str,
        top_k: int,
        *,
        use_hybrid: bool | None = None,
        use_rerank: bool | None = None,
    ) -> SearchResponse:
        """在指定知识库内执行两阶段检索（粗排混合召回 → Rerank 精排过滤）。

        默认按 settings 中的全局开关执行；也可通过 use_hybrid / use_rerank 覆盖，
        便于离线评测脚本在同一进程内对比「纯向量」与「混合检索 + Rerank」的效果差异。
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

        hybrid_enabled = (
            settings.ENABLE_HYBRID_SEARCH
            if use_hybrid is None
            else use_hybrid
        )
        rerank_enabled = (
            settings.ENABLE_RERANK if use_rerank is None else use_rerank
        )

        # 开启混合检索或精排时，先扩大粗排候选池（如 Top 15），再精排收口到 top_k
        recall_k = (
            max(top_k, settings.HYBRID_RECALL_K)
            if (hybrid_enabled or rerank_enabled)
            else top_k
        )

        if hybrid_enabled:
            # 并行执行：等百炼 Embedding HTTP 返回的同时，把当前库纯文本块拉出来，几乎零额外耗时
            query_vector, kb_chunks = await asyncio.gather(
                asyncio.to_thread(get_embedding_model().embed_query, query),
                asyncio.to_thread(
                    list_knowledge_base_chunks, knowledge_base_id
                ),
            )
            dense_hits = await asyncio.to_thread(
                search_chunks, query_vector, knowledge_base_id, recall_k
            )
            dense_candidates = normalize_dense_hits(dense_hits)
            bm25_candidates = bm25_search(query, kb_chunks, limit=recall_k)
            candidates = rrf_fuse(
                dense_candidates, bm25_candidates, limit=recall_k
            )
        else:
            # 纯向量基线模式：仅走 Milvus 语义检索
            query_vector = await asyncio.to_thread(
                get_embedding_model().embed_query, query
            )
            dense_hits = await asyncio.to_thread(
                search_chunks, query_vector, knowledge_base_id, recall_k
            )
            candidates = normalize_dense_hits(dense_hits)

        if rerank_enabled:
            final_candidates = await rerank_candidates(
                query, candidates, top_k=top_k
            )
        else:
            final_candidates = candidates[:top_k]

        return SearchResponse(
            query=query,
            total=len(final_candidates),
            results=[self._to_result_item(item) for item in final_candidates],
        )

    def _to_result_item(self, candidate: dict) -> SearchResultItem:
        """把统一后的扁平候选字典映射成对外响应结构，保留完整溯源信息。"""

        metadata = candidate.get("metadata") or {}

        return SearchResultItem(
            text=candidate["text"],
            score=float(candidate["score"]),
            doc_id=candidate["doc_id"],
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
