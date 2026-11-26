"""Day 16 联调脚本：验证请假提交 + 审批 + 扣年假余额。

会写入数据（提交申请、审批扣款），脚本用 try/finally 在结束时：
删除测试申请及其审批记录，并把张三 2026 年假余额恢复原样。
用法（在 backend 目录下）：
    python scripts/check_day16.py
"""

import asyncio
import sys
from decimal import Decimal
from pathlib import Path

import httpx
from sqlalchemy import delete, update

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import AsyncSessionFactory
from app.main import app
from app.models.leave_application import LeaveApplication
from app.models.leave_approval import LeaveApproval
from app.models.leave_balance import LeaveBalance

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


async def cleanup(app_id, emp_id, used0, rem0) -> None:
    """删除测试申请/审批记录，并恢复年假余额"""

    async with AsyncSessionFactory() as db:
        if app_id is not None:
            await db.execute(
                delete(LeaveApproval).where(
                    LeaveApproval.application_id == app_id
                )
            )
            await db.execute(
                delete(LeaveApplication).where(
                    LeaveApplication.id == app_id
                )
            )
        if emp_id is not None and used0 is not None and rem0 is not None:
            await db.execute(
                update(LeaveBalance)
                .where(
                    LeaveBalance.employee_id == emp_id,
                    LeaveBalance.year == 2026,
                )
                .values(used_days=used0, remaining_days=rem0)
            )
        await db.commit()
    print("清理完成：删除测试申请/审批记录并恢复张三余额")


async def main() -> None:
    test_app_id = None
    zhangsan_emp = None
    used0 = None
    rem0 = None

    transport = httpx.ASGITransport(app=app)
    try:
        async with httpx.AsyncClient(
            transport=transport, base_url="http://test"
        ) as client:
            # 1. 未登录提交 -> 401
            r = await client.post(
                "/api/v1/leave-applications",
                json={
                    "leave_type": "annual",
                    "start_date": "2026-06-01",
                    "end_date": "2026-06-02",
                },
            )
            assert r.status_code == 401, r.text
            print("1. 未登录提交 -> 401")

            # 2. 张三登录
            zs = await login(client, "zhangsan")
            print("2. 张三登录成功")

            # 3. 记录张三 2026 初始余额（种子 total=10 used=2 remaining=8）
            r = await client.get(
                "/api/v1/leave-balances/me/2026", headers=zs
            )
            assert r.status_code == 200, r.text
            init_balance = r.json()
            zhangsan_emp = init_balance["employee_id"]
            used0 = Decimal(str(init_balance["used_days"]))
            rem0 = Decimal(str(init_balance["remaining_days"]))
            print(f"3. 张三初始余额: used={used0}, remaining={rem0}")
            assert used0 == Decimal("2.00")
            assert rem0 == Decimal("8.00")

            # 4. 张三提交 2 天年假 -> 201, pending, days=2
            r = await client.post(
                "/api/v1/leave-applications",
                json={
                    "leave_type": "annual",
                    "start_date": "2026-06-01",
                    "end_date": "2026-06-02",
                    "reason": "联调测试",
                },
                headers=zs,
            )
            assert r.status_code == 201, r.text
            created = r.json()
            test_app_id = created["id"]
            assert created["status"] == "pending", created
            assert float(created["days"]) == 2.0, created
            print(f"4. 提交年假申请 id={test_app_id}, days=2, status=pending")

            # 5. 结束早于开始 -> 400
            r = await client.post(
                "/api/v1/leave-applications",
                json={
                    "leave_type": "annual",
                    "start_date": "2026-06-02",
                    "end_date": "2026-06-01",
                },
                headers=zs,
            )
            assert r.status_code == 400, r.text
            print("5. 结束早于开始 -> 400")

            # 6. 2025 年无余额，申请年假 -> 400
            r = await client.post(
                "/api/v1/leave-applications",
                json={
                    "leave_type": "annual",
                    "start_date": "2025-06-01",
                    "end_date": "2025-06-02",
                },
                headers=zs,
            )
            assert r.status_code == 400, r.text
            print("6. 2025 年无余额申请年假 -> 400")

            # 7. 普通员工查待审批 -> 403
            r = await client.get(
                "/api/v1/leave-applications/pending", headers=zs
            )
            assert r.status_code == 403, r.text
            print("7. 员工查待审批 -> 403")

            # 8. 普通员工审批 -> 403
            r = await client.post(
                f"/api/v1/leave-applications/{test_app_id}/approve",
                json={"result": "approved", "comment": "x"},
                headers=zs,
            )
            assert r.status_code == 403, r.text
            print("8. 员工审批 -> 403")

            # 9. admin 登录（SYSTEM_ADMIN）
            admin = await login(client, "admin")
            print("9. admin 登录成功")

            # 10. admin 查待审批 -> 列表包含刚提交的那条
            r = await client.get(
                "/api/v1/leave-applications/pending", headers=admin
            )
            assert r.status_code == 200, r.text
            pending_ids = [item["id"] for item in r.json()]
            assert test_app_id in pending_ids, pending_ids
            print(f"10. 待审批列表包含 id={test_app_id}")

            # 11. admin 审批通过 -> approved
            r = await client.post(
                f"/api/v1/leave-applications/{test_app_id}/approve",
                json={"result": "approved", "comment": "同意"},
                headers=admin,
            )
            assert r.status_code == 200, r.text
            assert r.json()["status"] == "approved", r.text
            print("11. admin 审批通过 -> approved")

            # 12. 张三余额被扣 2 天：used 2->4, remaining 8->6
            r = await client.get(
                "/api/v1/leave-balances/me/2026", headers=zs
            )
            after = r.json()
            print(f"12. 审批后张三余额: used={after['used_days']}, remaining={after['remaining_days']}")
            assert float(after["used_days"]) == 4.0
            assert float(after["remaining_days"]) == 6.0

            # 13. 重复审批 -> 400
            r = await client.post(
                f"/api/v1/leave-applications/{test_app_id}/approve",
                json={"result": "approved", "comment": "再来一次"},
                headers=admin,
            )
            assert r.status_code == 400, r.text
            print("13. 重复审批 -> 400")

        print("\n全部检查通过 ✅")
    finally:
        await cleanup(test_app_id, zhangsan_emp, used0, rem0)


if __name__ == "__main__":
    asyncio.run(main())
