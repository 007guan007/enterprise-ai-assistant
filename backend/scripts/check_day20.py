"""Day 20 联调脚本：验证对话持久化（新建会话 / 落库 / 历史列表 / 详情 / 多轮上下文 / 越权 / 分页）。

会真实调用大模型并写入 chat schema，脚本结束时会删除本次创建的会话与消息。
用法（在 backend 目录下）：
    python scripts/check_day20.py
"""

import asyncio
import sys
from pathlib import Path

import httpx
from sqlalchemy import delete

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import AsyncSessionFactory
from app.main import app
from app.models.chat_message import ChatMessage
from app.models.conversation import Conversation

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


async def chat(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    message: str,
    conversation_id: int | None = None,
) -> dict:
    """调用通用助手接口，可选带入要延续的会话 ID"""

    payload: dict = {"message": message}
    if conversation_id is not None:
        payload["conversation_id"] = conversation_id

    r = await client.post(
        "/api/v1/assistant/chat", json=payload, headers=headers
    )
    assert r.status_code == 200, r.text
    return r.json()


async def cleanup(conversation_id: int) -> None:
    """删除本次测试创建的会话及其消息，避免污染历史数据"""

    async with AsyncSessionFactory() as db:
        await db.execute(
            delete(ChatMessage).where(
                ChatMessage.conversation_id == conversation_id
            )
        )
        await db.execute(
            delete(Conversation).where(Conversation.id == conversation_id)
        )
        await db.commit()


async def main() -> None:
    conversation_id: int | None = None
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", timeout=120
    ) as client:
        try:
            # 1. 未登录 -> 401
            r = await client.post(
                "/api/v1/assistant/chat", json={"message": "你好"}
            )
            assert r.status_code == 401, r.text
            print("1. 未登录 -> 401")

            # 2. 张三登录
            zs = await login(client, "zhangsan")
            print("2. 张三登录成功")

            # 3. 首轮对话不传 conversation_id -> 自动新建会话并落库
            body = await chat(
                client, zs, "你好，我的工号是 A12345，请记住。"
            )
            conversation_id = body["conversation_id"]
            assert conversation_id >= 1, body
            print(
                f"3. 新建会话 -> conversation_id={conversation_id}, "
                f"intent={body['intent']}"
            )

            # 4. 历史会话列表应包含刚建的会话（最近活跃排第一）
            r = await client.get("/api/v1/conversations", headers=zs)
            assert r.status_code == 200, r.text
            listing = r.json()
            ids = [item["id"] for item in listing["items"]]
            assert conversation_id in ids, listing
            assert listing["items"][0]["id"] == conversation_id, listing
            print(
                f"4. 会话列表 -> total={listing['total']}, "
                f"首条 id={listing['items'][0]['id']}"
            )

            # 5. 会话详情应含「用户消息 + 助手回复」两条，角色顺序正确
            r = await client.get(
                f"/api/v1/conversations/{conversation_id}", headers=zs
            )
            assert r.status_code == 200, r.text
            detail = r.json()
            roles = [m["role"] for m in detail["messages"]]
            assert roles == ["user", "assistant"], detail
            print(
                f"5. 会话详情 -> messages={len(roles)}, roles={roles}"
            )

            # 6. 带 conversation_id 继续对话 -> 落到同一会话，历史增到 4 条；
            #    第二轮问上轮内容，模型能依据历史上下文回答
            body = await chat(
                client, zs, "我刚才告诉你的工号是多少？", conversation_id
            )
            assert body["conversation_id"] == conversation_id, body
            r = await client.get(
                f"/api/v1/conversations/{conversation_id}", headers=zs
            )
            detail = r.json()
            assert len(detail["messages"]) == 4, detail
            print(
                f"6. 多轮上下文 -> 同一会话, messages=4, "
                f"answer={body['answer'][:40]}..."
            )

            # 7. 越权：赵六访问张三的会话 -> 404（不暴露「存在但无权」）
            zl = await login(client, "zhaoliu")
            r = await client.get(
                f"/api/v1/conversations/{conversation_id}", headers=zl
            )
            assert r.status_code == 404, r.text
            print("7. 赵六访问张三会话 -> 404")

            # 8. 分页：limit=1 只返回 1 条，total 不受影响
            r = await client.get(
                "/api/v1/conversations?skip=0&limit=1", headers=zs
            )
            assert r.status_code == 200, r.text
            page = r.json()
            assert len(page["items"]) == 1, page
            assert page["total"] >= 1, page
            print(
                f"8. 分页 -> items=1, total={page['total']}"
            )

        finally:
            # 9. 清理本次测试数据
            if conversation_id is not None:
                await cleanup(conversation_id)
                print("9. 已清理测试会话")

    print("\n全部检查通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
