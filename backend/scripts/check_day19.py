"""Day 19 联调脚本：验证业务工具（年假余额 / 请假记录 / 报销记录）与多工具协同。

会真实调用大模型，不写数据库，无需清理。
用法（在 backend 目录下）：
    python scripts/check_day19.py
"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app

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
) -> dict:
    """调用通用助手接口，返回响应体"""

    r = await client.post(
        "/api/v1/assistant/chat",
        json={"message": message},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    return r.json()


async def main() -> None:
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

        # 3~5. 三个业务问句应命中 business 意图，且都有回答
        cases = [
            ("我今年还剩多少天年假？", "年假余额"),
            ("我都提交过哪些请假申请，审批到哪一步了？", "请假记录"),
            ("我的报销申请现在是什么状态？", "报销记录"),
        ]
        for index, (question, name) in enumerate(cases, start=3):
            body = await chat(client, zs, question)
            assert body["intent"] == "business", body
            assert body["answer"], body
            print(
                f"{index}. {name} -> intent={body['intent']}, "
                f"answer={body['answer'][:40]}..."
            )

        # 6. 多工具协同：一句话同时问年假和请假，模型一轮可并行调多个业务工具
        body = await chat(
            client, zs, "我今年年假还剩几天？我的请假申请都审批完了吗？"
        )
        assert body["intent"] == "business", body
        assert body["answer"], body
        print(
            f"6. 多工具协同 -> intent={body['intent']}, "
            f"answer={body['answer'][:40]}..."
        )

    print("\n全部检查通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
