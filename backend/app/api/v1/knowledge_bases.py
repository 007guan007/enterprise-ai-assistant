from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_knowledge_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.knowledge_base import (
    KnowledgeBaseCreate,
    KnowledgeBaseListResponse,
    KnowledgeBaseResponse,
    KnowledgeBaseUpdate,
)
from app.services.knowledge_base_service import knowledge_base_service

router = APIRouter(prefix="/knowledge-bases", tags=["知识库管理"])


@router.get("", response_model=KnowledgeBaseListResponse)
async def list_knowledge_bases(
    skip: Annotated[int, Query(ge=0, description="跳过条数")] = 0,
    limit: Annotated[int, Query(ge=1, le=100, description="每页条数")] = 20,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """分页查询知识库列表（所有登录用户可用）"""

    return await knowledge_base_service.list_knowledge_bases(
        db, skip, limit
    )


@router.get("/{knowledge_base_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(
    knowledge_base_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询知识库详情（所有登录用户可用）"""

    return await knowledge_base_service.get_knowledge_base(
        db, knowledge_base_id
    )


@router.post(
    "",
    response_model=KnowledgeBaseResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_knowledge_base(
    kb_data: KnowledgeBaseCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_knowledge_admin),
):
    """创建知识库（系统管理员 / 知识库管理员）"""

    return await knowledge_base_service.create_knowledge_base(
        db, kb_data, current_user
    )


@router.put("/{knowledge_base_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(
    knowledge_base_id: int,
    kb_data: KnowledgeBaseUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_knowledge_admin),
):
    """更新知识库（系统管理员 / 知识库管理员）"""

    return await knowledge_base_service.update_knowledge_base(
        db, knowledge_base_id, kb_data
    )


@router.delete(
    "/{knowledge_base_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_knowledge_base(
    knowledge_base_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_knowledge_admin),
):
    """删除知识库（系统管理员 / 知识库管理员）"""

    await knowledge_base_service.delete_knowledge_base(
        db, knowledge_base_id
    )
