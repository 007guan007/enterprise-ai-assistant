"""Day 15 联调脚本：验证年假余额查询接口。临时脚本，跑通后可删除。

纯读接口、无副作用。用法（在 backend 目录下）：
    python scripts/check_day15.py
"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app

PASSWORD = "Passw0rd@2026"


async def login(
    client: httpx.AsyncClient, username: str
) -> dict[str, str]:
    """登录并返回带 Bearer Token 的请求头"""

    r = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def main() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as client:
        # 1. 未登录 -> 401
        r = await client.get("/api/v1/leave-balances/me/2026")
        assert r.status_code == 401, r.text
        print("1. 未登录 -> 401")

        # 2. 张三登录
        headers = await login(client, "zhangsan")
        print("2. 张三登录成功")

        # 3. 查自己 2026 余额 -> total=10, used=2, remaining=8
        r = await client.get(
            "/api/v1/leave-balances/me/2026", headers=headers
        )
        assert r.status_code == 200, r.text
        data = r.json()
        print(f"3. 张三 2026 余额: {data}")
        # Decimal 经 JSON 序列化后可能是字符串或数字，统一转 float 再比
        assert float(data["total_days"]) == 10.0
        assert float(data["used_days"]) == 2.0
        assert float(data["remaining_days"]) == 8.0
        zhangsan_employee_id = data["employee_id"]

        # 4. 该年没有余额 -> 404
        r = await client.get(
            "/api/v1/leave-balances/me/2025", headers=headers
        )
        assert r.status_code == 404, r.text
        print("4. 2025 无余额 -> 404")

        # 5. 非法年份（< 2000）-> 422
        r = await client.get(
            "/api/v1/leave-balances/me/1999", headers=headers
        )
        assert r.status_code == 422, r.text
        print("5. 非法年份 1999 -> 422")

        # 6. admin 查自己 -> 余额不同、员工 id 不同，证明"谁"由 Token 决定
        admin_headers = await login(client, "admin")
        r = await client.get(
            "/api/v1/leave-balances/me/2026", headers=admin_headers
        )
        assert r.status_code == 200, r.text
        admin_data = r.json()
        print(f"6. admin 2026 余额: {admin_data}")
        assert float(admin_data["remaining_days"]) == 10.0
        assert admin_data["employee_id"] != zhangsan_employee_id

        print("\n全部检查通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
