"""Day 21 联调脚本：验证 SSE 流式输出（事件顺序 / 落库 / 多轮 / 越权 404）。

会真实调用大模型并写入 chat schema，脚本结束时会删除本次创建的会话与消息。
用法（在 backend 目录下）：
    python scripts/check_day21.py
"""

import asyncio
import json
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


def parse_sse(lines) -> list[tuple[str, dict]]:
    """把 SSE 文本行解析成 [(事件名, data 字典)]

    每个事件形如：
        event: token
        data: {"content": "你"}
    """

    events: list[tuple[str, dict]] = []
    event_name = ""
    for line in lines:
        if line.startswith("event: "):
            event_name = line[len("event: ") :]
        elif line.startswith("data: "):
            events.append(
                (event_name, json.loads(line[len("data: ") :]))
            )
    return events


async def stream_chat(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    message: str,
    conversation_id: int | None = None,
) -> list[tuple[str, dict]]:
    """调用流式接口，收完整条流并解析成事件列表"""

    payload: dict = {"message": message}
    if conversation_id is not None:
        payload["conversation_id"] = conversation_id

    async with client.stream(
        "POST",
        "/api/v1/assistant/chat/stream",
        json=payload,
        headers=headers,
    ) as response:
        assert response.status_code == 200, await response.aread()
        assert response.headers["content-type"].startswith(
            "text/event-stream"
        )
        lines = [line async for line in response.aiter_lines()]

    return parse_sse(lines)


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
            async with client.stream(
                "POST",
                "/api/v1/assistant/chat/stream",
                json={"message": "你好"},
            ) as r:
                assert r.status_code == 401, await r.aread()
            print("1. 未登录 -> 401")

            # 2. 张三登录
            zs = await login(client, "zhangsan")
            print("2. 张三登录成功")

            # 3. 首轮流式对话：intent 先行、token 非空、done 带会话 ID
            events = await stream_chat(
                client, zs, "你好，我的工号是 A12345，请记住。"
            )
            names = [name for name, _ in events]
            assert names[0] == "intent", events
            assert events[0][1]["intent"] in {
                "knowledge",
                "business",
                "chat",
            }, events
            assert "error" not in names, events
            assert names[-1] == "done", events

            answer = "".join(
                data["content"]
                for name, data in events
                if name == "token"
            )
            assert answer, events
            conversation_id = events[-1][1]["conversation_id"]
            print(
                f"3. 流式新建会话 -> conversation_id={conversation_id}, "
                f"token 数={names.count('token')}, answer={answer[:40]}..."
            )

            # 4. 流结束后已落库：详情应是 user + assistant 两条
            r = await client.get(
                f"/api/v1/conversations/{conversation_id}", headers=zs
            )
            assert r.status_code == 200, r.text
            roles = [m["role"] for m in r.json()["messages"]]
            assert roles == ["user", "assistant"], r.json()
            print(f"4. 落库校验 -> messages={len(roles)}, roles={roles}")

            # 5. 带 conversation_id 再流式一轮：同一会话，历史增到 4 条
            events = await stream_chat(
                client, zs, "我刚才告诉你的工号是多少？", conversation_id
            )
            assert events[-1][0] == "done", events
            assert events[-1][1]["conversation_id"] == conversation_id

            answer = "".join(
                data["content"]
                for name, data in events
                if name == "token"
            )
            r = await client.get(
                f"/api/v1/conversations/{conversation_id}", headers=zs
            )
            assert len(r.json()["messages"]) == 4, r.json()
            print(
                f"5. 多轮上下文 -> messages=4, answer={answer[:40]}..."
            )

            # 6. 越权：赵六带张三的会话 ID 请求 -> 开流前返回 404
            zl = await login(client, "zhaoliu")
            async with client.stream(
                "POST",
                "/api/v1/assistant/chat/stream",
                json={
                    "message": "你好",
                    "conversation_id": conversation_id,
                },
                headers=zl,
            ) as r:
                assert r.status_code == 404, await r.aread()
            print("6. 赵六访问张三会话 -> 404")

        finally:
            # 7. 清理本次测试数据
            if conversation_id is not None:
                await cleanup(conversation_id)
                print("7. 已清理测试会话")

    print("\n全部检查通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
