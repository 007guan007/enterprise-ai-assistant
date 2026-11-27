"""Day 17 联调脚本：验证用户管理接口与 HR 审批权限。

会写入数据（创建测试用户），脚本用 try/finally 在结束时
删除测试用户及其角色关联。用法（在 backend 目录下）：
    python scripts/check_day17_users.py
"""

import asyncio
import sys
from pathlib import Path

import httpx
from sqlalchemy import delete, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import AsyncSessionFactory
from app.main import app
from app.models.user import User
from app.models.user_role import UserRole

PASSWORD = "Passw0rd@2026"
TEST_PASSWORD = "Test@12345"
TEST_USERNAME = "day17_test_user"
BAD_ROLE_USERNAME = "day17_bad_role"


async def login(
    client: httpx.AsyncClient,
    username: str,
    password: str = PASSWORD,
) -> dict[str, str]:
    """登录并返回带 Bearer Token 的请求头"""

    r = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def cleanup(usernames: list[str]) -> None:
    """删除测试用户及其角色关联"""

    async with AsyncSessionFactory() as db:
        result = await db.execute(
            select(User.id).where(User.username.in_(usernames))
        )
        user_ids = result.scalars().all()

        if user_ids:
            await db.execute(
                delete(UserRole).where(UserRole.user_id.in_(user_ids))
            )
            await db.execute(delete(User).where(User.id.in_(user_ids)))
            await db.commit()

    print("清理完成：删除测试用户及角色关联")


async def main() -> None:
    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            # 1. 未登录查用户列表 -> 401
            r = await client.get("/api/v1/users")
            assert r.status_code == 401, r.text
            print("1. 未登录查用户列表 -> 401")

            # 2. 普通员工查用户列表 -> 403
            zs = await login(client, "zhangsan")
            r = await client.get("/api/v1/users", headers=zs)
            assert r.status_code == 403, r.text
            print("2. 普通员工查用户列表 -> 403")

            # 3. admin 查用户列表
            admin = await login(client, "admin")
            r = await client.get("/api/v1/users", headers=admin)
            assert r.status_code == 200, r.text
            users = r.json()
            admin_row = next(
                (u for u in users if u["username"] == "admin"), None
            )
            assert admin_row is not None, users
            assert any(
                role["role_code"] == "SYSTEM_ADMIN"
                for role in admin_row["roles"]
            ), admin_row
            print(f"3. admin 查用户列表成功，共 {len(users)} 个用户")

            # 4. 创建测试用户 -> 201, active, EMPLOYEE
            r = await client.post(
                "/api/v1/users",
                json={
                    "username": TEST_USERNAME,
                    "password": TEST_PASSWORD,
                    "role_codes": ["EMPLOYEE"],
                },
                headers=admin,
            )
            assert r.status_code == 201, r.text
            created = r.json()
            new_user_id = created["id"]
            assert created["status"] == "active", created
            assert [role["role_code"] for role in created["roles"]] == [
                "EMPLOYEE"
            ], created
            print(f"4. 创建用户 id={new_user_id}, status=active, 角色 EMPLOYEE")

            # 5. 重复创建同名用户 -> 409
            r = await client.post(
                "/api/v1/users",
                json={
                    "username": TEST_USERNAME,
                    "password": TEST_PASSWORD,
                    "role_codes": ["EMPLOYEE"],
                },
                headers=admin,
            )
            assert r.status_code == 409, r.text
            print("5. 重复创建同名用户 -> 409")

            # 6. 使用不存在的角色编码 -> 400
            r = await client.post(
                "/api/v1/users",
                json={
                    "username": BAD_ROLE_USERNAME,
                    "password": TEST_PASSWORD,
                    "role_codes": ["NOT_EXIST_ROLE"],
                },
                headers=admin,
            )
            assert r.status_code == 400, r.text
            print("6. 非法角色编码 -> 400")

            # 7. 新用户用创建时设置的密码登录 -> 成功
            await login(client, TEST_USERNAME, TEST_PASSWORD)
            print("7. 新用户用创建时的密码登录成功")

            # 8. admin 禁用新用户 -> 200；新用户再登录 -> 401
            r = await client.patch(
                f"/api/v1/users/{new_user_id}/status",
                json={"status": "disabled"},
                headers=admin,
            )
            assert r.status_code == 200, r.text
            assert r.json()["status"] == "disabled", r.text

            r = await client.post(
                "/api/v1/auth/login",
                json={
                    "username": TEST_USERNAME,
                    "password": TEST_PASSWORD,
                },
            )
            assert r.status_code == 401, r.text
            print("8. 禁用后新用户登录 -> 401")

            # 9. admin 禁用自己 -> 400
            r = await client.patch(
                f"/api/v1/users/{admin_row['id']}/status",
                json={"status": "disabled"},
                headers=admin,
            )
            assert r.status_code == 400, r.text
            print("9. admin 禁用自己 -> 400")

            # 10. 修改新用户角色为 HR
            r = await client.put(
                f"/api/v1/users/{new_user_id}/roles",
                json={"role_codes": ["HR"]},
                headers=admin,
            )
            assert r.status_code == 200, r.text
            assert [role["role_code"] for role in r.json()["roles"]] == [
                "HR"
            ], r.text
            print("10. 修改新用户角色为 HR 成功")

            # 11. 王五（HR）查请假/报销待审批 -> 200
            hr = await login(client, "wangwu")
            r = await client.get(
                "/api/v1/leave-applications/pending", headers=hr
            )
            assert r.status_code == 200, r.text
            r = await client.get(
                "/api/v1/reimbursements/pending", headers=hr
            )
            assert r.status_code == 200, r.text
            print("11. HR 可查请假/报销待审批列表")

            # 12. 查询不存在的用户 -> 404
            r = await client.get("/api/v1/users/999999", headers=admin)
            assert r.status_code == 404, r.text
            print("12. 查询不存在的用户 -> 404")

        print("\n全部检查通过 ✅")
    finally:
        await cleanup([TEST_USERNAME, BAD_ROLE_USERNAME])


if __name__ == "__main__":
    asyncio.run(main())
