from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.search import SearchRequest, SearchResponse
from app.services.search_service import search_service

router = APIRouter(prefix="/knowledge-bases", tags=["知识检索"])


@router.post("/{knowledge_base_id}/search", response_model=SearchResponse)
async def search_knowledge_base(
    knowledge_base_id: int,
    search_data: SearchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """在指定知识库内做语义检索（所有登录用户可用）"""

    return await search_service.search(
        db, knowledge_base_id, search_data.query, search_data.top_k
    )
