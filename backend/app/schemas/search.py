from typing import Annotated

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    """检索请求：用一句自然语言问题去知识库里找最相关的文本块"""

    query: Annotated[
        str, Field(min_length=1, max_length=500, description="要检索的问题")
    ]

    top_k: Annotated[
        int, Field(ge=1, le=20, description="返回最相似的前 K 个文本块")
    ] = 5


class SearchResultItem(BaseModel):
    """单个检索结果：命中的文本块 + 来源信息。

    来源字段（文件名 / 页码 / 标题）是后续生成答案时做引用溯源用的。
    """

    text: str                    # 命中的文本块内容
    score: float                 # 相似度，COSINE 距离下越大越相似
    doc_id: int                  # 来源文档 ID，可跳转查看原文档
    filename: str | None = None  # 来源文件名
    page: int | None = None      # 来源页码（Markdown 没有页码，为 None）
    headers: dict[str, str] = Field(
        default_factory=dict,
        description="标题层级，如 {'h1': '员工手册', 'h2': '请假制度'}"
    )


class SearchResponse(BaseModel):
    """检索响应：一个问题对应的全部命中结果"""

    query: str                       # 原样带回问题，方便前端对应
    total: int                       # 命中条数
    results: list[SearchResultItem]
