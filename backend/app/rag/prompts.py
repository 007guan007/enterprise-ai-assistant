from langchain_core.messages import HumanMessage, SystemMessage

from app.rag.splitter import HEADER_LEVELS
from app.schemas.search import SearchResultItem

# 系统提示：把模型约束成"只依据资料作答"，尽最大努力降低编造
SYSTEM_PROMPT = """你是一个企业知识库问答助手。请严格依据「参考资料」回答用户问题。

要求：
1. 只使用参考资料中的信息作答，不要使用资料以外的知识，不要编造。
2. 如果参考资料无法回答该问题，直接回复「根据现有资料无法回答该问题」，不要猜测。
3. 引用参考资料时用 [编号] 标注来源，例如 [1]、[2]。
4. 用简洁、准确的中文回答。"""


def build_messages(
    sources: list[SearchResultItem], question: str
) -> list:
    """把检索片段和问题拼成发给大模型的消息列表。

    sources 按顺序编号 [1]、[2]…，编号与返回给前端的 sources 列表一一对应，
    这样答案里的 [1] 能对上具体是哪段来源。
    """

    user_prompt = f"""参考资料：
{_format_context(sources)}

用户问题：{question}"""

    return [
        SystemMessage(content=SYSTEM_PROMPT),
        HumanMessage(content=user_prompt),
    ]


def _format_context(sources: list[SearchResultItem]) -> str:
    """把片段格式化成带编号和来源的上下文文本"""

    blocks = []
    for index, item in enumerate(sources, start=1):
        # 每块前面标明来源，模型引用时能对应到文件/页码/章节
        blocks.append(f"[{index}] {_describe_source(item)}\n{item.text}")

    return "\n\n".join(blocks)


def _describe_source(item: SearchResultItem) -> str:
    """拼一段人类可读的来源描述，如「faq.md > 第2页 > 员工手册 > 请假制度」"""

    parts = [item.filename] if item.filename else []

    if item.page is not None:
        parts.append(f"第{item.page}页")

    # 按 h1→h3 的顺序拼标题，保证层级不会乱序
    for level in HEADER_LEVELS:
        value = item.headers.get(level)
        if value:
            parts.append(value)

    return " > ".join(parts)
