from app.core.config import settings
from app.rag.milvus_store import get_milvus_client


def insert_chunks(
    document_id: int,
    knowledge_base_id: int,
    filename: str,
    chunks: list[dict],
    vectors: list[list[float]],
) -> None:
    """把文档的全部文本块和对应向量批量写入 Milvus。

    id 规则为 "文档ID_块序号"，用 upsert 写入：
    重复处理同一文档时会覆盖旧记录，不会产生重复向量。
    """

    client = get_milvus_client()

    data = []
    # chunks 与 vectors 一一对应（由处理流程保证长度相同）
    for chunk, vector in zip(chunks, vectors):
        record_id = f"{document_id}_{chunk['chunk_index']}"

        data.append(
            {
                "id": record_id,
                "vector": vector,
                "text": chunk["text"],
                "doc_id": document_id,
                "knowledge_base_id": knowledge_base_id,
                "chunk_index": chunk["chunk_index"],
                # 文件名、页码（Markdown 的标题层级也放进来）供回答溯源
                "metadata": {
                    "filename": filename,
                    "page": chunk["page"],
                    **chunk["headers"],
                },
            }
        )

    client.upsert(
        collection_name=settings.MILVUS_COLLECTION,
        data=data,
    )


def delete_document_vectors(document_id: int) -> None:
    """删除某个文档在 Milvus 中的所有向量"""

    client = get_milvus_client()

    client.delete(
        collection_name=settings.MILVUS_COLLECTION,
        filter=f"doc_id == {document_id}",
    )


def delete_knowledge_base_vectors(knowledge_base_id: int) -> None:
    """删除某个知识库在 Milvus 中的所有向量（删库时用）"""

    client = get_milvus_client()

    client.delete(
        collection_name=settings.MILVUS_COLLECTION,
        filter=f"knowledge_base_id == {knowledge_base_id}",
    )


def search_chunks(
    query_vector: list[float],
    knowledge_base_id: int,
    limit: int = 5,
) -> list[dict]:
    """在指定知识库内检索与问题最相似的文本块。

    返回 Milvus 的命中列表，每项含 id / distance / entity（含 text 等字段）。
    限定 knowledge_base_id，避免检索到其他知识库的内容。
    """

    client = get_milvus_client()

    results = client.search(
        collection_name=settings.MILVUS_COLLECTION,
        data=[query_vector],
        filter=f"knowledge_base_id == {knowledge_base_id}",
        limit=limit,
        output_fields=[
            "text",
            "doc_id",
            "knowledge_base_id",
            "chunk_index",
            "metadata",
        ],
    )

    # results 是“每个查询向量一组命中”，这里只查了一个问题，取第一组
    return results[0] if results else []


def list_knowledge_base_chunks(
    knowledge_base_id: int,
    limit: int = 2000,
) -> list[dict]:
    """拉取指定知识库的全部文本块（不拉 1536 维向量），供应用层 BM25 关键词检索使用。

    按 knowledge_base_id 隔离，避免跨库检索；limit 设上限防止单库异常过大拖垮内存。
    """

    client = get_milvus_client()

    return client.query(
        collection_name=settings.MILVUS_COLLECTION,
        filter=f"knowledge_base_id == {knowledge_base_id}",
        output_fields=[
            "id",
            "text",
            "doc_id",
            "knowledge_base_id",
            "chunk_index",
            "metadata",
        ],
        limit=limit,
    )
