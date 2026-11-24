"""Day 12 联调脚本：验证文档上传→后台解析切分→向量化入库→检索→删除清理全链路。

临时脚本，跑通后可删除。用法（在 backend 目录下）：
    python scripts/check_day12.py
"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings
from app.main import app
from app.rag.embedding import get_embedding_model
from app.rag.milvus_store import get_milvus_client
from app.rag.vector_store import search_chunks
from app.services.document_service import UPLOAD_DIR

USERNAME = "admin"
PASSWORD = "Passw0rd@2026"

MD_CONTENT = """# 员工手册

## 请假制度

员工每年享有带薪年假 10 天。请假需提前一天在系统提交申请，由直属主管审批后生效。

## 报销制度

差旅报销需在出差结束后 7 个工作日内提交发票，财务审核通过后 3 个工作日内打款。
"""


def milvus_count(expr: str) -> int:
    """按过滤条件统计 Milvus 中的记录数"""

    client = get_milvus_client()
    res = client.query(
        collection_name=settings.MILVUS_COLLECTION,
        filter=expr,
        output_fields=["count(*)"],
    )
    return res[0]["count(*)"] if res else 0


async def wait_milvus_count(
    expr: str, expected: int, timeout: float = 15.0
) -> int:
    """轮询等待 Milvus 删除生效，返回最终计数。

    Milvus 的 delete 是异步标记删除，删除后立即 query 仍可能读到旧数据，
    需过几秒才真正消失，所以测试里要轮询而不是立刻断言。
    """

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        count = await asyncio.to_thread(milvus_count, expr)
        if count == expected or loop.time() > deadline:
            return count
        await asyncio.sleep(0.5)


async def wait_milvus_at_least(
    expr: str, minimum: int, timeout: float = 15.0
) -> int:
    """轮询等待 Milvus 写入可见，直到计数 >= minimum 或超时。

    写入和删除一样有可见性延迟，刚 upsert 完立即 query 可能读到 0。
    """

    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        count = await asyncio.to_thread(milvus_count, expr)
        if count >= minimum or loop.time() > deadline:
            return count
        await asyncio.sleep(0.5)


async def upload_and_wait(client, headers, kb_id: int, filename: str) -> dict:
    """上传文档并返回处理后的详情。

    ASGITransport 会等整个 ASGI 调用结束（含后台任务），
    所以这里拿到响应后，后台处理已经跑完了。
    """

    r = await client.post(
        f"/api/v1/knowledge-bases/{kb_id}/documents",
        files={"file": (filename, MD_CONTENT.encode("utf-8"), "text/markdown")},
        headers=headers,
    )
    assert r.status_code == 201, r.text
    doc_id = r.json()["id"]

    r = await client.get(f"/api/v1/documents/{doc_id}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def main() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as client:
        # 1. 登录系统管理员
        r = await client.post(
            "/api/v1/auth/login",
            json={"username": USERNAME, "password": PASSWORD},
        )
        assert r.status_code == 200, r.text
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        print("1. 登录成功")

        # 2. 创建测试知识库
        r = await client.post(
            "/api/v1/knowledge-bases",
            json={"name": "Day12联调库", "description": "临时测试，跑完删除"},
            headers=headers,
        )
        assert r.status_code == 201, r.text
        kb_id = r.json()["id"]
        print(f"2. 创建知识库 id={kb_id}")

        # 3-4. 上传文档 A，检查自动处理结果
        doc_a = await upload_and_wait(client, headers, kb_id, "test_a.md")
        print(
            f"3. 文档A id={doc_a['id']} 处理结果："
            f"status={doc_a['status']} chunk_count={doc_a['chunk_count']}"
        )
        assert doc_a["status"] == "success", doc_a
        assert doc_a["chunk_count"] > 0

        # 5. 语义检索命中验证
        query_vector = await asyncio.to_thread(
            get_embedding_model().embed_query, "请假需要提前几天申请？"
        )
        hits = await asyncio.to_thread(search_chunks, query_vector, kb_id, 3)
        assert hits, "检索没有任何命中"
        print(f"4. 检索命中 {len(hits)} 条：")
        for hit in hits:
            meta = hit["entity"].get("metadata") or {}
            print(
                f"   distance={hit['distance']:.4f} "
                f"section={meta.get('h2')} "
                f"text={hit['entity']['text'][:24]}..."
            )

        # 6. 删除文档 A → 该文档向量应清空
        r = await client.delete(
            f"/api/v1/documents/{doc_a['id']}", headers=headers
        )
        assert r.status_code == 204, r.text
        left = await wait_milvus_count(f"doc_id == {doc_a['id']}", 0)
        print(f"5. 删除文档A后，其向量剩余 {left} 条")
        assert left == 0

        # 7-8. 上传文档 B，为验证删库清向量做准备
        doc_b = await upload_and_wait(client, headers, kb_id, "test_b.md")
        assert doc_b["status"] == "success", doc_b
        kb_vectors = await wait_milvus_at_least(
            f"knowledge_base_id == {kb_id}", 1
        )
        print(f"6. 文档B处理后，知识库共有向量 {kb_vectors} 条")
        assert kb_vectors > 0

        # 9. 删除知识库 → 整库向量清空 + 磁盘目录删除 + 文档记录级联删除
        r = await client.delete(
            f"/api/v1/knowledge-bases/{kb_id}", headers=headers
        )
        assert r.status_code == 204, r.text

        kb_vectors = await wait_milvus_count(
            f"knowledge_base_id == {kb_id}", 0
        )
        dir_exists = (UPLOAD_DIR / str(kb_id)).exists()
        r = await client.get(
            f"/api/v1/documents/{doc_b['id']}", headers=headers
        )
        print(
            f"7. 删除知识库后：剩余向量={kb_vectors} "
            f"上传目录存在={dir_exists} 文档B查询状态={r.status_code}"
        )
        assert kb_vectors == 0
        assert not dir_exists
        assert r.status_code == 404

        print("\n全部检查通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
