from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.agent import AssistantChatRequest, AssistantChatResponse
from app.services.assistant_service import assistant_service

router = APIRouter(prefix="/assistant", tags=["智能助手"])


@router.post("/chat", response_model=AssistantChatResponse)
async def chat_with_assistant(
    data: AssistantChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """通用智能助手：自动识别意图，走知识库问答或普通对话（登录用户可用）"""

    # 本轮问答要落库到会话，需要请求级的数据库会话
    return await assistant_service.chat(db, current_user, data)
