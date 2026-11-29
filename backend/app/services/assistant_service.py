from fastapi import HTTPException
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.agent.graph import build_assistant_graph
from app.models.chat_message import ChatMessage
from app.models.conversation import Conversation
from app.models.user import User
from app.repositories.chat_message_repository import chat_message_repository
from app.repositories.conversation_repository import conversation_repository
from app.schemas.agent import AssistantChatRequest, AssistantChatResponse

# 会话标题取首条用户消息的前若干字符，作为列表里的简短标识
TITLE_MAX_LENGTH = 50


class AssistantService:

    def _to_lc_message(self, message: ChatMessage) -> HumanMessage | AIMessage:
        """把库里的历史消息还原成 LangChain 消息，供多轮上下文使用"""

        if message.role == "user":
            return HumanMessage(content=message.content)
        return AIMessage(content=message.content)

    async def chat(
        self,
        db: AsyncSession,
        current_user: User,
        data: AssistantChatRequest,
    ) -> AssistantChatResponse:
        """通用助手：带历史上下文走图，再把本轮的问答落库"""

        graph = build_assistant_graph()

        # 继续已有对话：校验归属（越权/不存在统一 404）并取历史消息
        conversation: Conversation | None = None
        history: list[ChatMessage] = []
        if data.conversation_id is not None:
            conversation = await conversation_repository.get_by_id_for_user(
                db, data.conversation_id, current_user.id
            )
            if conversation is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="对话不存在",
                )
            history = await chat_message_repository.list_by_conversation(
                db, conversation.id
            )

        # 历史消息在前、本次用户消息在最后，模型据此理解多轮上下文；
        # 用户身份、知识库 ID 仍由后端写入，模型无法指定
        initial_state = {
            "messages": [
                *[self._to_lc_message(item) for item in history],
                HumanMessage(content=data.message),
            ],
            "intent": "",
            "user_id": current_user.id,
            "knowledge_base_id": data.knowledge_base_id,
            "sources": [],
        }

        result = await graph.ainvoke(initial_state)

        # 图正常结束时，最后一条一定是模型的最终回答（不再带工具调用）
        answer = result["messages"][-1].content

        # 落库放在跑图之后：新建会话 + 存「用户消息、助手回复」+ 刷新活跃时间，
        # 同一事务提交，避免图执行失败时留下空会话或半截消息
        try:
            if conversation is None:
                conversation = await conversation_repository.create(
                    db,
                    Conversation(
                        user_id=current_user.id,
                        title=data.message[:TITLE_MAX_LENGTH],
                    ),
                )

            await chat_message_repository.create(
                db,
                ChatMessage(
                    conversation_id=conversation.id,
                    role="user",
                    content=data.message,
                ),
            )
            await chat_message_repository.create(
                db,
                ChatMessage(
                    conversation_id=conversation.id,
                    role="assistant",
                    content=answer,
                ),
            )
            await conversation_repository.touch(db, conversation)
            await db.commit()

        except Exception:
            await db.rollback()
            raise

        return AssistantChatResponse(
            answer=answer,
            intent=result["intent"],
            sources=result["sources"],
            conversation_id=conversation.id,
        )


# 模块级单例，API 层直接复用
assistant_service = AssistantService()
