"""Day 18 联调脚本：验证通用助手接口（意图路由 + 知识库工具）。

会真实调用大模型与 Milvus，不写入数据库，无需清理。
用法（在 backend 目录下）：
    python scripts/check_day18.py
"""

import asyncio
import sys
from pathlib import Path

import httpx
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import AsyncSessionFactory
from app.main import app
from app.models.knowledge_base import KnowledgeBase

PASSWORD = "Passw0rd@2026"


async def login(
    client: httpx.AsyncClient,
    username: str,
) -> dict[str, str]:
    """登录并返回带 Bearer Token 的请求头"""

    r = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def get_any_knowledge_base_id() -> int | None:
    """从数据库取一个真实存在的知识库 ID"""

    async with AsyncSessionFactory() as db:
        result = await db.execute(
            select(KnowledgeBase.id).order_by(KnowledgeBase.id).limit(1)
        )
        return result.scalar_one_or_none()


async def main() -> None:
    kb_id = await get_any_knowledge_base_id()
    assert kb_id is not None, "数据库里没有知识库，请先执行 init_data.sql"

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", timeout=120
    ) as client:
        # 1. 未登录 -> 401
        r = await client.post(
            "/api/v1/assistant/chat", json={"message": "你好"}
        )
        assert r.status_code == 401, r.text
        print("1. 未登录 -> 401")

        # 2. 张三登录
        zs = await login(client, "zhangsan")
        print("2. 张三登录成功")

        # 3. 普通对话 -> 200，answer 非空
        r = await client.post(
            "/api/v1/assistant/chat",
            json={"message": "你好，请用一句话介绍你自己"},
            headers=zs,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["answer"], body
        print(
            f"3. 普通对话 -> intent={body['intent']}, "
            f"answer={body['answer'][:40]}..."
        )

        # 4. 知识库问答 -> 200，answer 非空
        #    种子知识库没有文档，检索为空时工具应返回固定话术
        r = await client.post(
            "/api/v1/assistant/chat",
            json={
                "message": "请假需要提前几天申请？",
                "knowledge_base_id": kb_id,
            },
            headers=zs,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["answer"], body
        print(
            f"4. 知识库问答(kb={kb_id}) -> intent={body['intent']}, "
            f"sources={len(body['sources'])}, "
            f"answer={body['answer'][:40]}..."
        )

        # 5. 指定不存在的知识库 -> 工具报错由 ToolNode 兜底，整体仍返回 200
        r = await client.post(
            "/api/v1/assistant/chat",
            json={
                "message": "请假制度是怎么规定的？",
                "knowledge_base_id": 999999,
            },
            headers=zs,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["answer"], body
        print(
            f"5. 不存在的知识库 -> 工具错误已兜底, "
            f"answer={body['answer'][:40]}..."
        )

    print("\n全部检查通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
