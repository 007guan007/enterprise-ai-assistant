from fastapi import APIRouter, Depends, File, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_knowledge_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.document import DocumentListResponse, DocumentResponse
from app.services.document_service import document_service

# 文档接口路径同时包含知识库嵌套路径和独立的 /documents 路径，
# 所以这里不统一加 prefix，路径在各个装饰器里写全
router = APIRouter(tags=["文档管理"])


@router.post(
    "/knowledge-bases/{knowledge_base_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    knowledge_base_id: int,
    file: UploadFile = File(..., description="PDF / TXT / Markdown 文件"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_knowledge_admin),
):
    """上传文档到指定知识库（系统管理员 / 知识库管理员）"""

    return await document_service.upload_document(
        db, knowledge_base_id, file
    )


@router.get(
    "/knowledge-bases/{knowledge_base_id}/documents",
    response_model=DocumentListResponse,
)
async def list_documents(
    knowledge_base_id: int,
    skip: int = Query(0, ge=0, description="跳过条数"),
    limit: int = Query(20, ge=1, le=100, description="每页条数"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询某个知识库下的文档列表（所有登录用户可用）"""

    return await document_service.list_documents(
        db, knowledge_base_id, skip, limit
    )


@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """查询文档详情（所有登录用户可用）"""

    return await document_service.get_document(db, document_id)


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_document(
    document_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_knowledge_admin),
):
    """删除文档（系统管理员 / 知识库管理员）"""

    await document_service.delete_document(db, document_id)
