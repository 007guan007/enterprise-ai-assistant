from typing import Annotated

from langchain_core.messages import ToolMessage
from langchain_core.tools import InjectedToolCallId, tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from app.db.session import AsyncSessionFactory
from app.schemas.search import SearchResultItem
from app.services.search_service import search_service

# 检索不到任何片段时的固定回答
NO_CONTEXT_ANSWER = "根据现有资料无法回答该问题。"


def _format_for_model(results: list[SearchResultItem]) -> str:
    """把检索片段拼成带编号和来源的文本，交给大模型组织回答"""

    blocks = []
    for index, item in enumerate(results, start=1):
        source = item.filename or "未知来源"
        blocks.append(f"[{index}]（来源：{source}）\n{item.text}")

    return "\n\n".join(blocks)


def build_knowledge_search_tool():
    """构建知识库检索工具。

    模型只能看到 query 一个参数，知识库 ID 由后端从状态注入（InjectedState），
    不允许模型自行指定检索哪个知识库。

    工具每次调用自己开数据库会话：模型一轮可能并行发起多个检索，
    ToolNode 会并发执行，若共用同一个请求级会话就会抢同一条连接而报错。
    """

    @tool
    async def search_knowledge(
        query: Annotated[str, "要在企业知识库中检索的问题或关键词"],
        state: Annotated[dict, InjectedState],
        tool_call_id: Annotated[str, InjectedToolCallId],
    ) -> Command:
        """在企业知识库中检索与问题相关的文档片段，用于回答制度、流程等知识类问题。"""

        # 知识库 ID 来自后端状态，不来自模型参数
        knowledge_base_id = state.get("knowledge_base_id")
        if knowledge_base_id is None:
            return Command(
                update={
                    "messages": [
                        ToolMessage(
                            content="当前对话没有关联知识库，无法检索知识库内容。",
                            tool_call_id=tool_call_id,
                        )
                    ]
                }
            )

        # 知识库不存在时 search_service 会抛 404，
        # 由 ToolNode 转成错误消息交回模型，向用户给出合理提示
        async with AsyncSessionFactory() as db:
            result = await search_service.search(
                db, knowledge_base_id, query, top_k=5
            )

        if not result.results:
            return Command(
                update={
                    "messages": [
                        ToolMessage(
                            content=NO_CONTEXT_ANSWER,
                            tool_call_id=tool_call_id,
                        )
                    ],
                    "sources": [],
                }
            )

        # 工具结果写回消息，同时把命中片段写入 sources 供前端展示出处
        return Command(
            update={
                "messages": [
                    ToolMessage(
                        content=_format_for_model(result.results),
                        tool_call_id=tool_call_id,
                    )
                ],
                "sources": [
                    item.model_dump() for item in result.results
                ],
            }
        )

    return search_knowledge
