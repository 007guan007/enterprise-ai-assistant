"""AI 基础设施冒烟测试。

依次验证：
1. DeepSeek 对话模型可调用
2. 百炼 Embedding 模型可调用且维度正确
3. Milvus 可建库建集合、可写入、可检索

用法（在项目根目录执行，确保能找到 .env）：
    python backend/scripts/check_ai_infra.py
"""

import sys
from pathlib import Path

# 直接运行时 sys.path 不含 backend，手动加入，保证能 import app 包
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from langchain_core.messages import HumanMessage

from app.core.config import settings
from app.rag.embedding import EMBEDDING_DIM, get_embedding_model
from app.rag.llm import get_chat_model
from app.rag.milvus_store import ensure_collection, ensure_database, get_milvus_client


def check_chat_model() -> None:
    """第 1 步：验证 DeepSeek 对话模型。"""
    llm = get_chat_model(temperature=0)  # 温度设 0，输出更稳定
    message = llm.invoke([HumanMessage(content="请只回复：AI 服务正常")])
    print(f"[1/3] DeepSeek 对话成功 -> {message.content}")


def check_embedding_model() -> list[float]:
    """第 2 步：验证百炼 Embedding 模型，返回一条测试向量供下一步复用。"""
    vector = get_embedding_model().embed_query("企业知识库检索测试文本")
    if len(vector) != EMBEDDING_DIM:
        raise RuntimeError(f"向量维度不符：期望 {EMBEDDING_DIM}，实际 {len(vector)}")
    print(f"[2/3] 百炼 Embedding 成功 -> 维度 {len(vector)}")
    return vector


def check_milvus(vector: list[float]) -> None:
    """第 3 步：验证 Milvus 写入与检索，完成后清理测试数据。"""
    # 先保证项目 Database 和 Collection 存在（两个函数都是幂等的）
    ensure_database()
    ensure_collection()
    client = get_milvus_client()

    test_id = "smoke_test_chunk"
    client.upsert(
        collection_name=settings.MILVUS_COLLECTION,
        data=[
            {
                "id": test_id,  # 主键，固定值方便重复运行
                "vector": vector,  # 上一步生成的 1536 维向量
                "text": "这是冒烟测试写入的一条分块",
                "doc_id": 0,
                "knowledge_base_id": 0,  # 测试数据统一挂在 0 号知识库下
                "chunk_index": 0,
                "metadata": {"source": "check_ai_infra.py"},
            }
        ],
    )

    # 用同一条向量检索自己；consistency_level=Strong 保证能读到刚写入的数据
    hits = client.search(
        collection_name=settings.MILVUS_COLLECTION,
        data=[vector],
        limit=1,
        output_fields=["text"],
        consistency_level="Strong",
    )
    if not hits or not hits[0]:
        raise RuntimeError("Milvus 检索无结果，写入或索引可能有问题")
    hit = hits[0][0]
    print(
        f"[3/3] Milvus 写入并检索成功 -> id={hit['id']}, "
        f"distance={hit['distance']:.4f}, text={hit['entity']['text']}"
    )

    # 删除测试数据，保持 Collection 干净
    client.delete(collection_name=settings.MILVUS_COLLECTION, ids=[test_id])


def main() -> None:
    print("开始 AI 基础设施冒烟测试 ...")
    check_chat_model()
    vector = check_embedding_model()
    check_milvus(vector)
    print("全部通过：DeepSeek / Embedding / Milvus 均可用")


if __name__ == "__main__":
    main()
