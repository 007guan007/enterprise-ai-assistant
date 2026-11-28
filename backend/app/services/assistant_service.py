from langchain_core.messages import HumanMessage

from app.agent.graph import build_assistant_graph
from app.models.user import User
from app.schemas.agent import AssistantChatRequest, AssistantChatResponse


class AssistantService:

    async def chat(
        self,
        current_user: User,
        data: AssistantChatRequest,
    ) -> AssistantChatResponse:
        """通用助手：意图路由后走知识库问答或普通对话"""

        # 每次请求构建一张图，工具各自管理数据库会话
        graph = build_assistant_graph()

        # 用户身份和知识库 ID 由后端写入状态，不允许模型自行指定
        initial_state = {
            "messages": [HumanMessage(content=data.message)],
            "intent": "",
            "user_id": current_user.id,
            "knowledge_base_id": data.knowledge_base_id,
            "sources": [],
        }

        result = await graph.ainvoke(initial_state)

        # 图正常结束时，最后一条一定是模型的最终回答（不再带工具调用）
        answer = result["messages"][-1].content

        return AssistantChatResponse(
            answer=answer,
            intent=result["intent"],
            sources=result["sources"],
        )


# 模块级单例，API 层直接复用
assistant_service = AssistantService()
