from typing import Annotated

from pydantic import BaseModel, Field

from app.schemas.search import SearchResultItem


class ChatRequest(BaseModel):
    """RAG 问答请求：用问题在知识库里检索并生成答案"""

    question: Annotated[
        str, Field(min_length=1, max_length=500, description="用户的问题")
    ]

    top_k: Annotated[
        int, Field(ge=1, le=20, description="检索多少个相关片段作为上下文")
    ] = 5


class ChatResponse(BaseModel):
    """RAG 问答响应：答案 + 回答所依据的来源片段。

    sources 直接复用检索结果的 SearchResultItem，前端据此展示出处。
    """

    question: str
    answer: str
    sources: list[SearchResultItem]
