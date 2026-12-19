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

    conversation_id: Annotated[
        int | None,
        Field(
            default=None,
            ge=1,
            description="可选：继续已有对话时传入会话 ID；不传则自动新建会话",
        ),
    ]


class AssistantChatResponse(BaseModel):
    """通用助手响应：最终回答 + 命中的意图 + 会话 ID + 知识库出处"""

    answer: str

    # 本轮对话所属的会话 ID：新建或继续的都是这个会话
    conversation_id: int

    # 路由结果：knowledge 表示走了知识库问答，chat 表示普通对话
    intent: str

    # 知识库问答命中的片段，供前端展示出处；普通对话为空
    sources: list[SearchResultItem] = []


class AssistantResumeRequest(BaseModel):
    """人工确认（HITL）后恢复挂起图的请求契约。"""

    thread_id: Annotated[
        str, Field(min_length=1, max_length=128, description="挂起时后端返回的线程 ID")
    ]

    approved: Annotated[
        bool, Field(description="用户是否确认执行写操作：True 确认提交，False 取消")
    ]

    message: Annotated[
        str, Field(min_length=1, max_length=2000, description="本轮用户的原始提问（用于最终落库）")
    ]

    conversation_id: Annotated[
        int | None,
        Field(
            default=None,
            ge=1,
            description="可选：所属会话 ID；新建会话时为 None",
        ),
    ] = None
