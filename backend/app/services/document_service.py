import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from starlette import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.repositories.document_repository import document_repository
from app.repositories.knowledge_base_repository import knowledge_base_repository
from app.schemas.document import DocumentListResponse, DocumentResponse

# 允许上传的文件扩展名（需求：PDF、TXT、Markdown）
ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md"}

# 单个文件大小上限：20MB
MAX_UPLOAD_SIZE = 20 * 1024 * 1024

# 上传文件根目录：backend/uploads（本文件位于 backend/app/services）
UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"


class DocumentService:

    async def list_documents(
        self,
        db: AsyncSession,
        knowledge_base_id: int,
        skip: int = 0,
        limit: int = 20,
    ) -> DocumentListResponse:
        """按知识库分页查询文档列表"""

        # 知识库不存在时返回 404，而不是返回空列表（避免误导）
        kb = await knowledge_base_repository.get_by_id(
            db, knowledge_base_id
        )
        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="知识库不存在",
            )

        items = await document_repository.get_list_by_knowledge_base(
            db, knowledge_base_id, skip, limit
        )
        total = await document_repository.count_by_knowledge_base(
            db, knowledge_base_id
        )

        return DocumentListResponse(
            total=total,
            items=[
                DocumentResponse.model_validate(item)
                for item in items
            ],
        )

    async def get_document(
        self,
        db: AsyncSession,
        document_id: int,
    ) -> Document:
        """查询文档详情，不存在则返回 404"""

        document = await document_repository.get_by_id(db, document_id)

        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="文档不存在",
            )

        return document

    async def upload_document(
        self,
        db: AsyncSession,
        knowledge_base_id: int,
        file: UploadFile,
    ) -> Document:
        """上传文档：校验 → 存磁盘 → 写数据库记录"""

        # 第 1 步：确认目标知识库存在
        kb = await knowledge_base_repository.get_by_id(
            db, knowledge_base_id
        )
        if kb is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="知识库不存在",
            )

        # 第 2 步：校验文件名和扩展名
        # Path(...).name 只保留文件名，去掉客户端可能带的目录部分（防路径穿越）
        original_name = Path(file.filename or "").name
        if not original_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="文件名不能为空",
            )

        suffix = Path(original_name).suffix.lower()
        if suffix not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="仅支持 PDF、TXT、Markdown 格式的文件",
            )

        # 第 3 步：读取内容并校验大小
        content = await file.read()
        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="文件内容为空",
            )
        if len(content) > MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="文件大小不能超过 20MB",
            )

        # 第 4 步：保存到磁盘
        # 文件存 uploads/{知识库ID}/，数据库只记相对路径，方便以后整体迁移
        relative_path = self._save_file(
            knowledge_base_id, original_name, content
        )

        # 第 5 步：写数据库记录，状态为 pending（等待 Day 12 的向量化处理）
        try:
            document = Document(
                knowledge_base_id=knowledge_base_id,
                filename=original_name,
                file_path=relative_path,
                file_type=suffix.lstrip("."),  # 存 "pdf" 而不是 ".pdf"
                status="pending",
                chunk_count=0,
            )

            document = await document_repository.create(db, document)
            await db.commit()

            return document

        except Exception:
            await db.rollback()
            # 写库失败时把刚存的文件删掉，避免磁盘上留下无记录的“孤儿文件”
            self._delete_file(relative_path)
            raise

    async def delete_document(
        self,
        db: AsyncSession,
        document_id: int,
    ) -> None:
        """删除文档：先删数据库记录，成功后再删磁盘文件。

        Milvus 中该文档的向量清理，在向量化功能实现后补充到这里。
        """

        document = await document_repository.get_by_id(db, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="文档不存在",
            )

        # 先记下路径，删除记录后还要用
        file_path = document.file_path

        try:
            await document_repository.delete(db, document)
            await db.commit()

        except Exception:
            await db.rollback()
            raise

        # 数据库删成功后再删文件；文件不存在也不报错
        self._delete_file(file_path)

    def _save_file(
        self,
        knowledge_base_id: int,
        original_name: str,
        content: bytes,
    ) -> str:
        """把文件写入 uploads/{知识库ID}/ 目录，返回相对路径。

        文件名加 8 位随机前缀，避免同名文件互相覆盖。
        """

        target_dir = UPLOAD_DIR / str(knowledge_base_id)
        # exist_ok=True：目录已存在不报错，第一次上传时自动创建
        target_dir.mkdir(parents=True, exist_ok=True)

        stored_name = f"{uuid.uuid4().hex[:8]}_{original_name}"
        absolute_path = target_dir / stored_name
        absolute_path.write_bytes(content)

        # 只返回相对 UPLOAD_DIR 的路径，如 "2/a1b2c3d4_员工手册.pdf"
        return f"{knowledge_base_id}/{stored_name}"

    def _delete_file(self, relative_path: str) -> None:
        """删除磁盘上的文件；文件本来就不存在时静默跳过"""

        (UPLOAD_DIR / relative_path).unlink(missing_ok=True)


document_service = DocumentService()
