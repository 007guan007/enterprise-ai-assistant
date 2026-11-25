"""Day 13 联调脚本：验证检索接口。临时脚本，跑通后可删除。

用法（在 backend 目录下）：python scripts/check_day13.py
"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app

USERNAME = "admin"
PASSWORD = "Passw0rd@2026"

MD_CONTENT = """# 员工手册

## 请假制度

员工每年享有带薪年假 10 天。请假需提前一天在系统提交申请，由直属主管审批后生效。

## 报销制度

差旅报销需在出差结束后 7 个工作日内提交发票，财务审核通过后 3 个工作日内打款。
"""


async def main() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test"
    ) as client:
        # 1. 未登录检索应 401
        r = await client.post(
            "/api/v1/knowledge-bases/1/search", json={"query": "x"}
        )
        assert r.status_code == 401, r.text
        print("1. 未登录检索 -> 401")

        # 2. 登录
        r = await client.post(
            "/api/v1/auth/login",
            json={"username": USERNAME, "password": PASSWORD},
        )
        assert r.status_code == 200, r.text
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        print("2. 登录成功")

        # 3. 创建测试知识库
        r = await client.post(
            "/api/v1/knowledge-bases",
            json={"name": "Day13检索库", "description": "临时测试"},
            headers=headers,
        )
        assert r.status_code == 201, r.text
        kb_id = r.json()["id"]
        print(f"3. 创建知识库 {kb_id}")

        # 4. 上传文档，ASGITransport 会等后台处理完成
        r = await client.post(
            f"/api/v1/knowledge-bases/{kb_id}/documents",
            files={"file": ("faq.md", MD_CONTENT.encode(), "text/markdown")},
            headers=headers,
        )
        assert r.status_code == 201, r.text
        doc_id = r.json()["id"]

        r = await client.get(
            f"/api/v1/documents/{doc_id}", headers=headers
        )
        assert r.json()["status"] == "success", r.text
        print(f"4. 文档处理完成，chunk_count={r.json()['chunk_count']}")

        # 5. 正常检索：命中、结果数与 total 一致、溯源字段齐全
        question = "请假需要提前几天申请？"
        r = await client.post(
            f"/api/v1/knowledge-bases/{kb_id}/search",
            json={"query": question, "top_k": 3},
            headers=headers,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["query"] == question
        assert data["total"] > 0
        assert len(data["results"]) == data["total"]

        top = data["results"][0]
        print(
            f"5. 检索 total={data['total']}，"
            f"第一名 score={top['score']:.4f} section={top['headers'].get('h2')}"
        )
        assert top["filename"] == "faq.md"
        assert top["doc_id"] == doc_id
        assert top["headers"].get("h2") == "请假制度"

        # 6. 空问题 -> 422（schema 校验拦截）
        r = await client.post(
            f"/api/v1/knowledge-bases/{kb_id}/search",
            json={"query": ""},
            headers=headers,
        )
        assert r.status_code == 422, r.text
        print("6. 空 query -> 422")

        # 7. top_k 越界 -> 422
        r = await client.post(
            f"/api/v1/knowledge-bases/{kb_id}/search",
            json={"query": "x", "top_k": 21},
            headers=headers,
        )
        assert r.status_code == 422, r.text
        print("7. top_k=21 -> 422")

        # 8. 不存在的知识库 -> 404
        r = await client.post(
            "/api/v1/knowledge-bases/999999/search",
            json={"query": "x"},
            headers=headers,
        )
        assert r.status_code == 404, r.text
        print("8. 不存在知识库 -> 404")

        # 9. 空知识库检索 -> total=0（有结果类型、无内容）
        r = await client.post(
            "/api/v1/knowledge-bases",
            json={"name": "Day13空库"},
            headers=headers,
        )
        empty_kb = r.json()["id"]
        r = await client.post(
            f"/api/v1/knowledge-bases/{empty_kb}/search",
            json={"query": "任意问题"},
            headers=headers,
        )
        assert r.status_code == 200 and r.json()["total"] == 0, r.text
        print("9. 空知识库检索 -> total=0")
        await client.delete(
            f"/api/v1/knowledge-bases/{empty_kb}", headers=headers
        )

        # 10. 清理测试知识库
        r = await client.delete(
            f"/api/v1/knowledge-bases/{kb_id}", headers=headers
        )
        assert r.status_code == 204, r.text
        print("10. 清理完成")

        print("\n全部检查通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
