from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from app.agent.state import AgentState
from app.agent.tools.business import business_tools
from app.agent.tools.knowledge import build_knowledge_search_tool
from app.rag.llm import get_chat_model

# 意图分类提示词：只输出一个词，方便解析
ROUTE_SYSTEM_PROMPT = """你是一个意图分类器。判断用户问题属于哪一类，只输出一个词：
knowledge：询问企业制度、流程、规定、文档等知识库内容
business：查询当前用户个人的业务数据，如年假余额、请假记录或审批进度、报销记录或进度
chat：其他普通对话、寒暄或与知识库、业务数据无关的问题
只输出 knowledge、business 或 chat 之一，不要输出任何其他内容。"""

# 工具节点系统提示词：知识库问答 + 个人业务数据查询共用
AGENT_SYSTEM_PROMPT = """你是一个企业智能助手，可以调用两类工具：
- search_knowledge：检索企业知识库，获取制度、流程、文档内容
- 业务查询工具：查询当前用户本人的年假余额、请假记录、报销记录

要求：
1. 涉及企业制度、流程、规定的问题，先调用 search_knowledge 检索，再依据检索结果作答，引用时用 [编号] 标注来源。
2. 涉及个人业务数据（年假、请假、报销）的问题，调用对应的业务查询工具，依据工具返回作答。
3. 业务工具只能查当前登录用户本人，你无法也不需要指定查他人；工具返回什么就据实回答。
4. 一个回复里若包含多个问题，可以一次调用多个工具分别查询。
5. 只依据工具返回的内容回答，不要编造；资料或数据不足时，如实说明无法回答。"""

# 普通对话节点的系统提示词：不允许编造业务数据
CHAT_SYSTEM_PROMPT = """你是一个企业内部的智能助手，可以友好地进行日常对话。

注意：涉及具体业务数据（如年假余额、请假记录、报销进度）时，
不要编造数据，应提示用户通过相应业务功能查询。"""


def _last_user_text(state: AgentState) -> str:
    """取最近一条用户消息的文本，供意图分类使用"""

    for message in reversed(state["messages"]):
        if isinstance(message, HumanMessage):
            return message.content
    return ""


async def route_intent(state: AgentState) -> dict:
    """意图路由节点：判断知识库问答、业务查询还是普通对话"""

    llm = get_chat_model(temperature=0)
    response = await llm.ainvoke(
        [
            SystemMessage(content=ROUTE_SYSTEM_PROMPT),
            HumanMessage(content=_last_user_text(state)),
        ]
    )

    raw = (response.content or "").strip().lower()
    if "knowledge" in raw:
        intent = "knowledge"
    elif "business" in raw:
        intent = "business"
    else:
        intent = "chat"

    return {"intent": intent}


def build_agent_node(tools):
    """知识库问答节点：绑定工具的大模型。

    模型返回的 AIMessage 可能带 tool_calls，由后面的条件边决定
    去执行工具还是直接结束；执行完工具后回到本节点继续生成。
    """

    llm = get_chat_model(temperature=0.2).bind_tools(tools)

    async def agent_node(state: AgentState) -> dict:
        messages = [
            SystemMessage(content=AGENT_SYSTEM_PROMPT),
            *state["messages"],
        ]
        response = await llm.ainvoke(messages)
        return {"messages": [response]}

    return agent_node


async def chat_node(state: AgentState) -> dict:
    """普通对话节点：不绑定工具，直接生成回答"""

    llm = get_chat_model(temperature=0.7)
    messages = [
        SystemMessage(content=CHAT_SYSTEM_PROMPT),
        *state["messages"],
    ]
    response = await llm.ainvoke(messages)

    return {"messages": [response]}


def route_by_intent(state: AgentState) -> str:
    """条件边：按意图选择分支节点"""

    return state["intent"]


def build_assistant_graph():
    """构建并编译助手工作流。

    结构：
        START → route ─(knowledge/business)→ agent ⇄ tools
                      └(chat)──────────────→ chat → END
        agent 没有工具调用时 → END
    """

    # 知识库工具 + 业务工具按域组合，共用一个 agent 节点
    tools = [build_knowledge_search_tool(), *business_tools]

    graph = StateGraph(AgentState)

    graph.add_node("route", route_intent)
    graph.add_node("agent", build_agent_node(tools))
    # handle_tool_errors=True：工具抛异常（如知识库不存在）时转成错误消息交回模型，
    # 由模型向用户解释，而不是让 500/404 直接冒到接口层
    graph.add_node("tools", ToolNode(tools, handle_tool_errors=True))
    graph.add_node("chat", chat_node)

    graph.add_edge(START, "route")

    graph.add_conditional_edges(
        "route",
        route_by_intent,
        {"knowledge": "agent", "business": "agent", "chat": "chat"},
    )

    # 有 tool_calls 去 tools，否则结束
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")

    graph.add_edge("chat", END)

    return graph.compile()
