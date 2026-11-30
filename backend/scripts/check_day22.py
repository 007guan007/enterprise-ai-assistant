"""Day 22 综合验收脚本：Agent 阶段收尾全链路验证。

覆盖：
1. 图与模型客户端 lru_cache 复用校验；
2. 多轮追问场景下的上下文意图路由（不误判为 chat）；
3. 跨数据源综合流式问答（业务工具 + 知识库 RAG 协同）；
4. 工具异常容错（不存在的知识库返回 200 友好提示）；
5. 结束后自动清理本次测试产生的所有会话与消息。

用法（在 backend 目录下）：
    python -u scripts/check_day22.py
"""

import asyncio
import json
import sys
from pathlib import Path

import httpx
from sqlalchemy import delete

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent.graph import build_assistant_graph
from app.db.session import AsyncSessionFactory
from app.main import app
from app.models.chat_message import ChatMessage
from app.models.conversation import Conversation
from app.rag.llm import get_chat_model

PASSWORD = "Passw0rd@2026"


async def login(client: httpx.AsyncClient, username: str) -> dict[str, str]:
    """登录并返回 Bearer Token 请求头"""

    r = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def parse_sse(lines: list[str]) -> list[tuple[str, dict]]:
    """把 SSE 响应文本行解析为 [(事件名, data 字典)]"""

    events: list[tuple[str, dict]] = []
    event_name = ""
    for line in lines:
        if line.startswith("event: "):
            event_name = line[len("event: ") :]
        elif line.startswith("data: "):
            events.append((event_name, json.loads(line[len("data: ") :])))
    return events


async def stream_chat(
    client: httpx.AsyncClient,
    headers: dict[str, str],
    message: str,
    conversation_id: int | None = None,
    knowledge_base_id: int | None = None,
) -> list[tuple[str, dict]]:
    """调用流式助手接口并解析全部 SSE 事件"""

    payload: dict = {"message": message}
    if conversation_id is not None:
        payload["conversation_id"] = conversation_id
    if knowledge_base_id is not None:
        payload["knowledge_base_id"] = knowledge_base_id

    async with client.stream(
        "POST",
        "/api/v1/assistant/chat/stream",
        json=payload,
        headers=headers,
    ) as response:
        assert response.status_code == 200, await response.aread()
        assert response.headers["content-type"].startswith("text/event-stream")
        lines = [line async for line in response.aiter_lines()]

    return parse_sse(lines)


def extract_answer(events: list[tuple[str, dict]]) -> str:
    """拼接所有 token 事件得到完整回答"""

    return "".join(
        data["content"] for name, data in events if name == "token"
    )


async def cleanup(conversation_ids: list[int]) -> None:
    """删除本次验收产生的测试会话及消息"""

    if not conversation_ids:
        return

    async with AsyncSessionFactory() as db:
        await db.execute(
            delete(ChatMessage).where(
                ChatMessage.conversation_id.in_(conversation_ids)
            )
        )
        await db.execute(
            delete(Conversation).where(Conversation.id.in_(conversation_ids))
        )
        await db.commit()


def check_cache_reuse() -> None:
    """校验编译后的图与多温度模型客户端均正确命中缓存"""

    g1 = build_assistant_graph()
    g2 = build_assistant_graph()
    assert g1 is g2, "build_assistant_graph 未命中 lru_cache"

    m0 = get_chat_model(temperature=0)
    get_chat_model(temperature=0.2)
    get_chat_model(temperature=0.7)
    assert get_chat_model(temperature=0) is m0, "get_chat_model 缓存发生踢出"
    print("1. 缓存复用校验通过（图单例 + 多温度模型客户端）")


async def main() -> None:
    check_cache_reuse()

    created_conversation_ids: list[int] = []
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", timeout=120
    ) as client:
        try:
            zs = await login(client, "zhangsan")
            print("2. 张三登录成功")

            # 3. 多轮追问上下文路由：先查年假，再简短追问“那报销呢？”
            events_1 = await stream_chat(
                client, zs, "帮我查一下我今年还剩多少天年假？"
            )
            names_1 = [name for name, _ in events_1]
            assert names_1[0] == "intent", events_1
            assert events_1[0][1]["intent"] == "business", events_1
            assert "status" in names_1, events_1
            assert "error" not in names_1 and names_1[-1] == "done", events_1

            conv_id = events_1[-1][1]["conversation_id"]
            created_conversation_ids.append(conv_id)
            print(
                f"3a. 首轮业务查询通过 -> intent=business, "
                f"answer={extract_answer(events_1)[:40]}..."
            )

            events_2 = await stream_chat(
                client, zs, "那报销呢？", conversation_id=conv_id
            )
            names_2 = [name for name, _ in events_2]
            assert names_2[0] == "intent", events_2
            assert events_2[0][1]["intent"] == "business", events_2
            assert "status" in names_2, events_2
            assert "error" not in names_2 and names_2[-1] == "done", events_2
            print(
                f"3b. 多轮追问路由通过 -> intent=business, "
                f"answer={extract_answer(events_2)[:40]}..."
            )

            # 4. 跨数据源综合问答（动态取一个已有知识库，没有则跳过）
            kb_resp = await client.get(
                "/api/v1/knowledge-bases", headers=zs
            )
            assert kb_resp.status_code == 200, kb_resp.text
            kb_items = kb_resp.json()["items"]
            if kb_items:
                kb_id = kb_items[0]["id"]
                events_3 = await stream_chat(
                    client,
                    zs,
                    "我还剩多少天年假？另外公司制度里对年假申请有什么规定？",
                    knowledge_base_id=kb_id,
                )
                names_3 = [name for name, _ in events_3]
                assert names_3[0] == "intent", events_3
                assert events_3[0][1]["intent"] in {
                    "knowledge",
                    "business",
                }, events_3
                assert "status" in names_3, events_3
                assert "error" not in names_3 and names_3[-1] == "done", events_3
                created_conversation_ids.append(
                    events_3[-1][1]["conversation_id"]
                )
                has_sources = "sources" in names_3
                print(
                    f"4. 跨数据源流式问答通过 -> kb_id={kb_id}, "
                    f"has_sources={has_sources}, "
                    f"answer={extract_answer(events_3)[:50]}..."
                )
            else:
                print("4. 当前无可用知识库，跳过跨数据源问答校验")

            # 5. 工具异常容错：不存在的知识库应由模型友好说明，不返回 404/error
            events_4 = await stream_chat(
                client,
                zs,
                "公司年假怎么申请？",
                knowledge_base_id=999999,
            )
            names_4 = [name for name, _ in events_4]
            assert "error" not in names_4 and names_4[-1] == "done", events_4
            created_conversation_ids.append(events_4[-1][1]["conversation_id"])
            answer_4 = extract_answer(events_4)
            assert answer_4, events_4
            print(f"5. 工具异常容错通过 -> answer={answer_4[:50]}...")

        finally:
            await cleanup(created_conversation_ids)
            print(
                f"6. 已清理本次创建的 {len(created_conversation_ids)} 个测试会话"
            )

    print("\nDay 22 全部综合验收通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
