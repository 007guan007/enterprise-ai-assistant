from functools import lru_cache

from pymilvus import DataType, MilvusClient

from app.core.config import settings
from app.rag.embedding import EMBEDDING_DIM


def ensure_database() -> None:
    """确保项目专属 Database 存在，已存在则跳过（幂等）。

    共享实例首次使用本项目时调用一次即可，正常的连接不需要每次检查。
    """
    client = MilvusClient(uri=f"http://{settings.MILVUS_HOST}:{settings.MILVUS_PORT}")
    if settings.MILVUS_DATABASE not in client.list_databases():
        client.create_database(settings.MILVUS_DATABASE)
    client.close()  # 建库用的临时连接，用完立即关闭


@lru_cache(maxsize=1)
def get_milvus_client() -> MilvusClient:
    """获取连接到项目专属 Database 的 Milvus 客户端。

    共享实例里还有别的项目的 Database，本项目只用 enterprise_ai_assistant，
    互不影响。调用前需确保项目库已存在（见 ensure_database）。
    """
    # 构造时直接指定 Database，连接一建立就指向项目库
    return MilvusClient(
        uri=f"http://{settings.MILVUS_HOST}:{settings.MILVUS_PORT}",
        db_name=settings.MILVUS_DATABASE,
    )


def ensure_collection() -> None:
    """确保知识库分块集合存在，已存在就直接跳过（幂等）。"""
    client = get_milvus_client()
    if client.has_collection(settings.MILVUS_COLLECTION):
        return

    # 显式声明字段，比动态字段更可控、过滤更可靠
    schema = client.create_schema(auto_id=False, enable_dynamic_field=True)
    schema.add_field("id", DataType.VARCHAR, is_primary=True, max_length=64)  # 主键，存"文档ID_分块序号"
    schema.add_field("vector", DataType.FLOAT_VECTOR, dim=EMBEDDING_DIM)      # 向量字段，1536 维
    schema.add_field("text", DataType.VARCHAR, max_length=8192)               # 分块原文
    schema.add_field("doc_id", DataType.INT64)                                # 所属文档 ID
    schema.add_field("knowledge_base_id", DataType.INT64)                     # 所属知识库 ID，检索时按它过滤
    schema.add_field("chunk_index", DataType.INT64)                           # 分块在原文中的序号
    schema.add_field("metadata", DataType.JSON)                               # 其他元数据（文件名、页码等）

    # 向量索引：AUTOINDEX 让 Milvus 自动选择索引类型；COSINE 用余弦相似度比较
    index_params = client.prepare_index_params()
    index_params.add_index(
        field_name="vector",
        index_type="AUTOINDEX",
        metric_type="COSINE",
    )

    client.create_collection(
        collection_name=settings.MILVUS_COLLECTION,
        schema=schema,
        index_params=index_params,
    )
    # 集合必须载入内存后才能被检索
    client.load_collection(settings.MILVUS_COLLECTION)
