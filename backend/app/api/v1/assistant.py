from fastapi import APIRouter, Depends

from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.agent import AssistantChatRequest, AssistantChatResponse
from app.services.assistant_service import assistant_service

router = APIRouter(prefix="/assistant", tags=["智能助手"])


@router.post("/chat", response_model=AssistantChatResponse)
async def chat_with_assistant(
    data: AssistantChatRequest,
    current_user: User = Depends(get_current_user),
):
    """通用智能助手：自动识别意图，走知识库问答或普通对话（登录用户可用）"""

    return await assistant_service.chat(current_user, data)
