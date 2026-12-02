"""FastAPI 接口边界与 SSE 流式协议测试（Mock 隔离，零数据库与大模型调用）。"""

import json

import pytest

from app.api.v1 import assistant as assistant_api
from app.core.dependencies import get_current_user
from app.main import app
from app.models.user import User


@pytest.mark.anyio
async def test_health_endpoints(async_client):
    """首页与健康检查接口无需登录即可返回 200"""

    r_root = await async_client.get("/")
    assert r_root.status_code == 200

    r_health = await async_client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/conversations"),
        ("GET", "/api/v1/users"),
        ("POST", "/api/v1/assistant/chat"),
        ("POST", "/api/v1/assistant/chat/stream"),
    ],
)
async def test_protected_routes_require_auth(async_client, method, path):
    """所有受保护接口未携带 Token 时统一返回 401"""

    kwargs = {"json": {"message": "你好"}} if method == "POST" else {}
    resp = await async_client.request(method, path, **kwargs)
    assert resp.status_code == 401


@pytest.mark.anyio
async def test_sse_stream_headers_and_event_protocol(async_client, monkeypatch):
    """通过 Mock 隔离真实大模型，验证 SSE 响应头与完整帧协议"""

    async def fake_current_user():
        return User(id=1, username="tester", status="active")

    async def fake_stream_chat(_user, _data):
        async def _gen():
            yield 'event: intent\ndata: {"intent": "business"}\n\n'
            yield 'event: status\ndata: {"stage": "tool"}\n\n'
            yield 'event: token\ndata: {"content": "您还剩 "}\n\n'
            yield 'event: token\ndata: {"content": "8 天年假"}\n\n'
            yield 'event: done\ndata: {"conversation_id": 99}\n\n'

        return _gen()

    app.dependency_overrides[get_current_user] = fake_current_user
    monkeypatch.setattr(
        assistant_api.assistant_service, "stream_chat", fake_stream_chat
    )

    try:
        async with async_client.stream(
            "POST",
            "/api/v1/assistant/chat/stream",
            json={"message": "我还剩多少年假"},
        ) as resp:
            assert resp.status_code == 200
            assert resp.headers["content-type"].startswith("text/event-stream")
            assert resp.headers["cache-control"] == "no-cache"
            assert resp.headers["x-accel-buffering"] == "no"
            lines = [line async for line in resp.aiter_lines()]
    finally:
        app.dependency_overrides.clear()

    # 解析所有 SSE 帧并校验事件顺序与内容
    events: list[tuple[str, dict]] = []
    current_event = ""
    for line in lines:
        if line.startswith("event: "):
            current_event = line[len("event: ") :]
        elif line.startswith("data: "):
            events.append((current_event, json.loads(line[len("data: ") :])))

    assert [name for name, _ in events] == [
        "intent",
        "status",
        "token",
        "token",
        "done",
    ]
    assert "".join(
        data["content"] for name, data in events if name == "token"
    ) == "您还剩 8 天年假"
    assert events[-1][1]["conversation_id"] == 99
