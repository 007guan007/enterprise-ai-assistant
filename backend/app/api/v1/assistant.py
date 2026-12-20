from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit_assistant
from app.db.session import get_db
from app.models.user import User
from app.schemas.agent import (
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantResumeRequest,
)
from app.services.assistant_service import assistant_service

router = APIRouter(prefix="/assistant", tags=["智能助手"])

# SSE 响应头：禁用各级缓存/代理缓冲，保证 token 逐字到达前端
SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
}


@router.post("/chat", response_model=AssistantChatResponse)
async def chat_with_assistant(
    data: AssistantChatRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(rate_limit_assistant),
):
    """通用智能助手：自动识别意图，走知识库问答或普通对话（登录用户可用）"""

    # 本轮问答要落库到会话，需要请求级的数据库会话
    return await assistant_service.chat(db, current_user, data)


@router.post("/chat/stream")
async def chat_with_assistant_stream(
    data: AssistantChatRequest,
    current_user: User = Depends(rate_limit_assistant),
):
    """通用智能助手（流式）：以 SSE 逐字返回回答（登录用户可用）。

    事件协议（每帧为 `event: 类型` + `data: JSON`）：
    - intent：{"intent": "knowledge|business|chat"}，路由结果
    - status：{"stage": "tool"}，工具执行中，前端可显示"查询中"
    - token：{"content": "..."}，模型逐字输出，前端按序拼接
    - interrupt：{"thread_id": "...", "action": "...", "title": "...", "summary": "...", "payload": {...}}，写操作人工确认挂起
    - sources：{"sources": [...]}，知识库出处（有才发）
    - done：{"conversation_id": 1}，本轮结束，前端记住会话 ID 以便续聊
    - error：{"message": "..."}，中途异常

    这里先 await 拿到流：会话归属校验等 404 必须在 HTTP 响应开始前完成，
    一旦开始流式发送，状态码就改不了了。
    校验与落库的数据库会话都由 service 自行开启和关闭，接口层不持有连接。
    """

    stream = await assistant_service.stream_chat(current_user, data)

    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.post("/chat/resume")
async def resume_assistant_stream(
    data: AssistantResumeRequest,
    current_user: User = Depends(rate_limit_assistant),
):
    """人工确认（HITL）后恢复挂起的智能助手流式输出（登录用户可用）。

    开流前完成 thread_id 归属、conversation_id 归属与挂起状态存在性校验（均不通过返回 404），
    校验通过后按相同 SSE 协议继续推送 token / sources / done。
    """

    stream = await assistant_service.resume_chat(current_user, data)

    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
