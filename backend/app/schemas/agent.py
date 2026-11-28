from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.search import SearchResultItem


class AssistantChatRequest(BaseModel):
    """通用助手请求：用户发一句话，可选指定用哪个知识库回答"""

    message: Annotated[
        str, Field(min_length=1, max_length=2000, description="用户发送的消息")
    ]

    knowledge_base_id: Annotated[
        int | None,
        Field(
            default=None,
            ge=1,
            description="可选：指定用于回答的知识库，不传则只走普通对话",
        ),
    ]


class AssistantChatResponse(BaseModel):
    """通用助手响应：最终回答 + 命中的意图 + 知识库出处"""

    answer: str

    # 路由结果：knowledge 表示走了知识库问答，chat 表示普通对话
    intent: str

    # 知识库问答命中的片段，供前端展示出处；普通对话为空
    sources: list[SearchResultItem] = []
