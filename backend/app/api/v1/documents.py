import logging
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Query,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, require_knowledge_admin
from app.db.session import AsyncSessionFactory, get_db
from app.models.user import User
from app.schemas.document import DocumentListResponse, DocumentResponse
from app.services.document_service import document_service

logger = logging.getLogger(__name__)


async def _process_in_background(document_id: int) -> None:
    """后台处理文档。

    后台任务在响应返回之后执行，请求级的 db session 已经关闭，
    所以这里必须用 AsyncSessionFactory 新建一个独立的 session。
    """

    async with AsyncSessionFactory() as db:
        try:
            await document_service.process_document(db, document_id)
        except Exception:
            # 失败状态已在 process_document 里记录，这里只补一条日志
            logger.exception("后台处理文档 %s 失败", document_id)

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
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="PDF / TXT / Markdown 文件"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_knowledge_admin),
):
    """上传文档到指定知识库（系统管理员 / 知识库管理员）。

    上传成功后立刻返回，解析、切分、向量化的处理放到后台执行，
    前端可以通过文档状态轮询处理进度。
    """

    document = await document_service.upload_document(
        db, knowledge_base_id, file
    )

    # 响应返回后自动触发后台处理
    background_tasks.add_task(_process_in_background, document.id)

    return document


@router.get(
    "/knowledge-bases/{knowledge_base_id}/documents",
    response_model=DocumentListResponse,
)
async def list_documents(
    knowledge_base_id: int,
    skip: Annotated[int, Query(ge=0, description="跳过条数")] = 0,
    limit: Annotated[int, Query(ge=1, le=100, description="每页条数")] = 20,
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


@router.post(
    "/documents/{document_id}/process",
    response_model=DocumentResponse,
)
async def process_document(
    document_id: int,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_knowledge_admin),
):
    """手动触发或重试文档处理（系统管理员 / 知识库管理员）。

    与上传接口保持一致：立刻重置为 pending 并返回，实际解析与向量化放到后台执行，
    前端通过 3 秒静默轮询自动刷新进度。
    """

    document = await document_service.mark_pending_for_retry(db, document_id)
    background_tasks.add_task(_process_in_background, document.id)
    return document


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
