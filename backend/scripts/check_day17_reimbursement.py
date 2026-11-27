"""Day 17 联调脚本：验证报销提交 + 审批闭环。

会写入数据（提交申请、审批），脚本用 try/finally 在结束时
删除测试报销申请及其审批记录。报销不涉及余额，无需恢复。
用法（在 backend 目录下）：
    python scripts/check_day17_reimbursement.py
"""

import asyncio
import sys
from pathlib import Path

import httpx
from sqlalchemy import delete

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import AsyncSessionFactory
from app.main import app
from app.models.reimbursement_application import ReimbursementApplication
from app.models.reimbursement_approval import ReimbursementApproval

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


async def cleanup(app_id) -> None:
    """删除测试报销申请及其审批记录"""

    if app_id is None:
        return
    async with AsyncSessionFactory() as db:
        await db.execute(
            delete(ReimbursementApproval).where(
                ReimbursementApproval.application_id == app_id
            )
        )
        await db.execute(
            delete(ReimbursementApplication).where(
                ReimbursementApplication.id == app_id
            )
        )
        await db.commit()
    print("清理完成：删除测试报销申请及审批记录")


async def main() -> None:
    test_app_id = None

    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            # 1. 未登录提交 -> 401
            r = await client.post(
                "/api/v1/reimbursements",
                json={"reimbursement_type": "travel", "amount": 100},
            )
            assert r.status_code == 401, r.text
            print("1. 未登录提交 -> 401")

            # 2. 张三登录
            zs = await login(client, "zhangsan")
            print("2. 张三登录成功")

            # 3. 张三查自己的报销 -> 含种子 approved 那条
            r = await client.get("/api/v1/reimbursements/me", headers=zs)
            assert r.status_code == 200, r.text
            mine = r.json()
            assert any(
                m["reimbursement_type"] == "travel"
                and float(m["amount"]) == 1200.5
                and m["status"] == "approved"
                for m in mine
            ), mine
            print(f"3. 张三报销列表含种子 approved 记录，共 {len(mine)} 条")

            # 4. 张三提交报销 500 元 -> 201, pending
            r = await client.post(
                "/api/v1/reimbursements",
                json={
                    "reimbursement_type": "travel",
                    "amount": 500.00,
                    "description": "联调测试",
                },
                headers=zs,
            )
            assert r.status_code == 201, r.text
            created = r.json()
            test_app_id = created["id"]
            assert created["status"] == "pending", created
            assert float(created["amount"]) == 500.0, created
            print(f"4. 提交报销 id={test_app_id}, amount=500.00, status=pending")

            # 5. 金额为 0 -> 422
            r = await client.post(
                "/api/v1/reimbursements",
                json={"reimbursement_type": "travel", "amount": 0},
                headers=zs,
            )
            assert r.status_code == 422, r.text
            print("5. 金额 0 -> 422")

            # 6. 普通员工查待审批 -> 403
            r = await client.get(
                "/api/v1/reimbursements/pending", headers=zs
            )
            assert r.status_code == 403, r.text
            print("6. 员工查待审批 -> 403")

            # 7. 普通员工审批 -> 403
            r = await client.post(
                f"/api/v1/reimbursements/{test_app_id}/approve",
                json={"result": "approved", "comment": "x"},
                headers=zs,
            )
            assert r.status_code == 403, r.text
            print("7. 员工审批 -> 403")

            # 8. admin 登录
            admin = await login(client, "admin")
            print("8. admin 登录成功")

            # 9. admin 查待审批 -> 含刚提交的那条
            r = await client.get(
                "/api/v1/reimbursements/pending", headers=admin
            )
            assert r.status_code == 200, r.text
            pending_ids = [item["id"] for item in r.json()]
            assert test_app_id in pending_ids, pending_ids
            print(f"9. 待审批列表包含 id={test_app_id}")

            # 10. admin 审批通过 -> approved
            r = await client.post(
                f"/api/v1/reimbursements/{test_app_id}/approve",
                json={"result": "approved", "comment": "同意报销"},
                headers=admin,
            )
            assert r.status_code == 200, r.text
            assert r.json()["status"] == "approved", r.text
            print("10. admin 审批通过 -> approved")

            # 11. 重复审批 -> 400
            r = await client.post(
                f"/api/v1/reimbursements/{test_app_id}/approve",
                json={"result": "rejected", "comment": "再来一次"},
                headers=admin,
            )
            assert r.status_code == 400, r.text
            print("11. 重复审批 -> 400")

        print("\n全部检查通过 ✅")
    finally:
        await cleanup(test_app_id)


if __name__ == "__main__":
    asyncio.run(main())
