from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentResponse(BaseModel):
    """返回文档信息时的数据结构。

    注意：故意不返回 file_path，那是服务器上的内部存储路径，
    前端不需要、也不应该知道。
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    knowledge_base_id: int  # 所属知识库
    filename: str           # 用户上传时的原始文件名
    file_type: str          # pdf / txt / md
    status: str                  # pending 待处理 / processing 处理中 / success 成功 / failed 失败
    chunk_count: int             # 切分后的文本块数量，处理完成后才有值
    error_message: str | None = None  # 处理失败时的可读原因，成功或待处理时为 None
    created_at: datetime


class DocumentListResponse(BaseModel):
    """文档分页列表"""

    total: int
    items: list[DocumentResponse]
