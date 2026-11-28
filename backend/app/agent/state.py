from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


def merge_sources(existing: list[dict], new: list[dict]) -> list[dict]:
    """合并多次工具调用返回的来源，按「文档 ID + 文本」去重。

    模型可能在一轮里并行调用多个工具，LangGraph 会并发执行它们，
    每个工具都往 sources 写结果；没有合并规则时同一步收到多个值会报错。
    """

    merged = list(existing)
    seen = {(item.get("doc_id"), item.get("text")) for item in merged}

    for item in new:
        key = (item.get("doc_id"), item.get("text"))
        if key not in seen:
            merged.append(item)
            seen.add(key)

    return merged


class AgentState(TypedDict):
    """LangGraph 助手状态：在节点之间流转的数据。

    TypedDict 只是类型提示，运行时的状态就是一个普通字典，
    节点返回的字典会按字段合并进当前状态。
    """

    # 对话消息列表。Annotated + add_messages 表示：
    # 节点返回的新消息会“追加”到列表，而不是覆盖整个列表
    messages: Annotated[list[AnyMessage], add_messages]

    # 意图分类结果：knowledge（知识库问答）/ chat（普通对话）
    intent: str

    # 当前登录用户 ID，业务工具按用户查数据时使用
    user_id: int

    # 知识库 ID；None 表示用户没有指定知识库
    knowledge_base_id: int | None

    # 知识库问答命中的片段，供前端展示回答出处；
    # merge_sources 允许并行工具调用在同一步合并结果（去重）
    sources: Annotated[list[dict], merge_sources]
