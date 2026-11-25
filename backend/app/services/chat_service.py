from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.llm import get_chat_model
from app.rag.prompts import build_messages
from app.schemas.chat import ChatResponse
from app.services.search_service import search_service

# 检索不到任何片段时的固定回答，不调用大模型
NO_CONTEXT_ANSWER = "根据现有资料无法回答该问题。"


class ChatService:

    async def chat(
        self,
        db: AsyncSession,
        knowledge_base_id: int,
        question: str,
        top_k: int,
    ) -> ChatResponse:
        """RAG 问答：检索相关片段 → 拼 prompt → 调大模型生成答案。"""

        # 复用检索逻辑（含知识库存在性校验，库不存在会抛 404）
        search_result = await search_service.search(
            db, knowledge_base_id, question, top_k
        )

        # 没检索到任何片段时直接返回固定话术，不调用大模型：
        # 既省钱，也避免模型在没有依据时硬编答案
        if not search_result.results:
            return ChatResponse(
                question=question,
                answer=NO_CONTEXT_ANSWER,
                sources=[],
            )

        # 拼 prompt 并调用 DeepSeek；temperature 调低以降低编造
        messages = build_messages(search_result.results, question)
        llm = get_chat_model(temperature=0.2)
        response = await llm.ainvoke(messages)

        return ChatResponse(
            question=question,
            answer=response.content,
            sources=search_result.results,
        )


chat_service = ChatService()
