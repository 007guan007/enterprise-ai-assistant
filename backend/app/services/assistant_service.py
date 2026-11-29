import json
from collections.abc import AsyncIterator

from fastapi import HTTPException
from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from app.agent.graph import build_assistant_graph
from app.db.session import AsyncSessionFactory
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

    async def _load_context(
        self,
        db: AsyncSession,
        current_user: User,
        data: AssistantChatRequest,
    ) -> tuple[Conversation | None, list[ChatMessage]]:
        """继续已有对话时校验归属并取历史；新建对话则返回空上下文。

        会话不存在或不属于当前用户统一 404，不暴露「存在但无权」。
        """

        if data.conversation_id is None:
            return None, []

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
        return conversation, history

    def _build_initial_state(
        self,
        current_user: User,
        data: AssistantChatRequest,
        history: list[ChatMessage],
    ) -> dict:
        """历史消息在前、本次用户消息在最后，模型据此理解多轮上下文。

        用户身份、知识库 ID 由后端写入，模型无法指定。
        """

        return {
            "messages": [
                *[self._to_lc_message(item) for item in history],
                HumanMessage(content=data.message),
            ],
            "intent": "",
            "user_id": current_user.id,
            "knowledge_base_id": data.knowledge_base_id,
            "sources": [],
        }

    async def chat(
        self,
        db: AsyncSession,
        current_user: User,
        data: AssistantChatRequest,
    ) -> AssistantChatResponse:
        """非流式对话：带历史上下文走图，再把本轮的问答落库"""

        graph = build_assistant_graph()
        conversation, history = await self._load_context(db, current_user, data)
        initial_state = self._build_initial_state(current_user, data, history)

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

    def _sse_event(self, event: str, data: dict) -> str:
        """按 SSE 格式拼一帧：event 行 + data 行 + 空行分隔"""

        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    async def stream_chat(
        self,
        current_user: User,
        data: AssistantChatRequest,
    ) -> AsyncIterator[str]:
        """流式对话入口：先用短生命周期会话完成校验，再返回事件流。

        这里必须是普通 async 函数而不是生成器：会话归属校验的 404 要在
        StreamingResponse 开始发送前抛出；一旦开始发流，状态码就改不了了。
        校验会话用完立刻关闭，流式期间不长期占用连接池；落库时另开会话。
        """

        async with AsyncSessionFactory() as db:
            conversation, history = await self._load_context(
                db, current_user, data
            )

        # 只带 ID 进生成器：会话对象随校验会话关闭已脱离，没必要再传
        conversation_id = conversation.id if conversation else None
        return self._stream_events(
            current_user, data, conversation_id, history
        )

    async def _stream_events(
        self,
        current_user: User,
        data: AssistantChatRequest,
        conversation_id: int | None,
        history: list[ChatMessage],
    ) -> AsyncIterator[str]:
        """跑图并逐帧产出 SSE 事件，完成后才落库"""

        graph = build_assistant_graph()
        initial_state = self._build_initial_state(current_user, data, history)

        intent_sent = False
        tool_status_sent = False
        final_state: dict = {}

        try:
            # values：每一步的完整状态（拿 intent、最终回答、sources）
            # messages：模型逐 token 输出（转发给前端显示，按节点过滤）
            async for mode, payload in graph.astream(
                initial_state, stream_mode=["values", "messages"]
            ):
                if mode == "values":
                    final_state = payload
                    # 路由节点跑完后第一次能拿到 intent，尽早告诉前端
                    if not intent_sent and payload.get("intent"):
                        intent_sent = True
                        yield self._sse_event(
                            "intent", {"intent": payload["intent"]}
                        )
                    continue

                chunk, metadata = payload
                node = metadata.get("langgraph_node")

                # 工具开始执行时通知前端，避免界面像卡住
                if node == "tools" and not tool_status_sent:
                    tool_status_sent = True
                    yield self._sse_event("status", {"stage": "tool"})
                    continue

                # 只转发最终回答节点的 token：route 节点输出的是意图分类，
                # 工具调用的 chunk 内容为空，都不会被误发
                if node not in ("agent", "chat"):
                    continue
                if not chunk.content:
                    continue

                yield self._sse_event("token", {"content": chunk.content})

            # 图正常结束后以最终 state 为准：token 只负责展示，
            # 落库用完整回答，避免流式丢包导致存下半截
            answer = final_state["messages"][-1].content
            sources = final_state["sources"]

            conversation_id = await self._persist_turn(
                current_user, data, conversation_id, answer
            )

            if sources:
                yield self._sse_event("sources", {"sources": sources})
            yield self._sse_event(
                "done", {"conversation_id": conversation_id}
            )

        except Exception:
            # 只在完整成功时落库；中途失败/断流都不留半截记录
            yield self._sse_event(
                "error", {"message": "生成回答失败，请稍后重试"}
            )

    async def _persist_turn(
        self,
        current_user: User,
        data: AssistantChatRequest,
        conversation_id: int | None,
        answer: str,
    ) -> int:
        """流式成功后落库，返回会话 ID。

        生成器在接口返回后才执行，不能依赖请求级 db，这里自开会话；
        「用户消息 + 助手回复 + 刷新活跃时间」同一事务提交，失败整体回滚。
        """

        async with AsyncSessionFactory() as db:
            try:
                if conversation_id is None:
                    conversation = await conversation_repository.create(
                        db,
                        Conversation(
                            user_id=current_user.id,
                            title=data.message[:TITLE_MAX_LENGTH],
                        ),
                    )
                else:
                    # 按 ID 重新取一次，让对象属于本会话，touch 才会写库
                    conversation = await db.get(Conversation, conversation_id)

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

                return conversation.id

            except Exception:
                await db.rollback()
                raise


# 模块级单例，API 层直接复用
assistant_service = AssistantService()
