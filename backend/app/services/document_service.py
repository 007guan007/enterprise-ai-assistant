import asyncio
import logging
import shutil
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile
from starlette import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.rag.embedding import get_embedding_model
from app.rag.loader import load_document
from app.rag.milvus_store import ensure_collection
from app.rag.splitter import split_document
from app.rag.vector_store import delete_document_vectors, insert_chunks
from app.repositories.document_repository import document_repository
from app.repositories.knowledge_base_repository import knowledge_base_repository
from app.schemas.document import DocumentListResponse, DocumentResponse

logger = logging.getLogger(__name__)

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

    async def mark_pending_for_retry(
        self,
        db: AsyncSession,
        document_id: int,
    ) -> Document:
        """手动重试前将文档重置为 pending 并清空旧错误信息，供后台异步任务接管"""

        document = await document_repository.get_by_id(db, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="文档不存在",
            )

        document.status = "pending"
        document.error_message = None
        await db.commit()
        return document

    async def process_document(
        self,
        db: AsyncSession,
        document_id: int,
    ) -> Document:
        """解析文档 → 切分 → 向量化 → 写入 Milvus，并更新处理状态。

        失败时把状态置为 failed 并记录 error_message，管理员可以通过重试接口再处理。
        """

        document = await document_repository.get_by_id(db, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="文档不存在",
            )

        # 先标记为处理中并清空旧错误，前端轮询时能看到进度
        document.status = "processing"
        document.error_message = None
        await db.commit()

        try:
            # 幂等确保 Milvus 集合存在
            await asyncio.to_thread(ensure_collection)

            # PDF 解析和切分属于同步 CPU / 磁盘操作，同样放线程池避免大文件阻塞事件循环
            file_path = UPLOAD_DIR / document.file_path
            pages = await asyncio.to_thread(
                load_document, file_path, document.file_type
            )
            if not pages:
                raise ValueError("文档中没有可用的文本内容")

            chunks = await asyncio.to_thread(
                split_document, pages, document.file_type
            )
            if not chunks:
                raise ValueError("文档切分后没有生成任何文本块")

            # 向量化是同步 HTTP 调用，放线程池执行，避免阻塞事件循环
            texts = [chunk["text"] for chunk in chunks]
            vectors = await asyncio.to_thread(
                get_embedding_model().embed_documents, texts
            )

            # 重试时先删掉旧向量，避免重复堆积
            await asyncio.to_thread(delete_document_vectors, document_id)

            await asyncio.to_thread(
                insert_chunks,
                document.id,
                document.knowledge_base_id,
                document.filename,
                chunks,
                vectors,
            )

            # 全部成功，记录块数、清空错误并置为成功状态
            document.status = "success"
            document.chunk_count = len(chunks)
            document.error_message = None
            await db.commit()

            return document

        except Exception as exc:
            await db.rollback()
            logger.exception("处理文档 %s 失败", document_id)

            # 记录失败状态与可读原因（截断至 500 字符），保留文档供管理员重试
            document.status = "failed"
            document.error_message = (str(exc) or "文档处理失败")[:500]
            await db.commit()

            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="文档处理失败，请稍后重试",
            ) from exc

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
        """删除文档：先清向量 → 再删数据库记录 → 最后删磁盘文件。

        先清向量是为了防泄漏：知识库还在，若向量残留，
        检索时仍会命中已删除文档的内容。向量删失败时数据库记录还没动，
        用户可以直接重试，不会留下"记录没了但内容还能被检索到"的状态。
        """

        document = await document_repository.get_by_id(db, document_id)
        if document is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="文档不存在",
            )

        # 先记下路径，删除记录后还要用
        file_path = document.file_path

        # 先清向量：失败直接抛出，此时文档记录还在，重试即可，不会泄漏
        await asyncio.to_thread(delete_document_vectors, document_id)

        try:
            await document_repository.delete(db, document)
            await db.commit()

        except Exception:
            await db.rollback()
            raise

        # 最后删磁盘文件；文件残留只占空间，不影响功能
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

    def delete_knowledge_base_files(self, knowledge_base_id: int) -> None:
        """删除整个知识库的上传目录（删库时调用）。

        uploads 按知识库ID分目录，整库删除时直接删掉这个目录即可；
        目录不存在（该库没传过文档）时静默跳过。
        """

        shutil.rmtree(
            UPLOAD_DIR / str(knowledge_base_id), ignore_errors=True
        )


document_service = DocumentService()
