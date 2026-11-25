"""Day 14 联调脚本：验证 RAG 问答闭环。临时脚本，跑通后可删除。

会真实调用 DeepSeek（少量 token）。用法（在 backend 目录下）：
    python scripts/check_day14.py
"""

import asyncio
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app
from app.services.chat_service import NO_CONTEXT_ANSWER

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
        # 1. 未登录 -> 401
        r = await client.post(
            "/api/v1/knowledge-bases/1/chat", json={"question": "x"}
        )
        assert r.status_code == 401, r.text
        print("1. 未登录问答 -> 401")

        # 2. 登录
        r = await client.post(
            "/api/v1/auth/login",
            json={"username": USERNAME, "password": PASSWORD},
        )
        assert r.status_code == 200, r.text
        headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
        print("2. 登录成功")

        # 3. 建库 + 上传文档并等处理完成
        r = await client.post(
            "/api/v1/knowledge-bases",
            json={"name": "Day14问答库", "description": "临时测试"},
            headers=headers,
        )
        kb_id = r.json()["id"]
        print(f"3. 创建知识库 {kb_id}")

        r = await client.post(
            f"/api/v1/knowledge-bases/{kb_id}/documents",
            files={"file": ("faq.md", MD_CONTENT.encode(), "text/markdown")},
            headers=headers,
        )
        doc_id = r.json()["id"]
        r = await client.get(
            f"/api/v1/documents/{doc_id}", headers=headers
        )
        assert r.json()["status"] == "success", r.text
        print(f"4. 文档处理完成，chunk_count={r.json()['chunk_count']}")

        # 5. 正常问答：有答案、有来源、来源命中请假制度
        r = await client.post(
            f"/api/v1/knowledge-bases/{kb_id}/chat",
            json={"question": "请假需要提前几天申请？"},
            headers=headers,
        )
        assert r.status_code == 200, r.text
        data = r.json()
        print("5. 问答结果：")
        print("   answer =", data["answer"])
        assert data["answer"].strip()
        assert data["answer"] != NO_CONTEXT_ANSWER
        assert data["sources"], "应该有来源片段"
        assert data["sources"][0]["headers"].get("h2") == "请假制度"
        print(f"   来源数={len(data['sources'])}，第一条 filenames={data['sources'][0]['filename']}")

        # 6. 空知识库问答 -> 固定话术、无来源（不调用大模型）
        r = await client.post(
            "/api/v1/knowledge-bases",
            json={"name": "Day14空库"},
            headers=headers,
        )
        empty_kb = r.json()["id"]
        r = await client.post(
            f"/api/v1/knowledge-bases/{empty_kb}/chat",
            json={"question": "随便问点什么"},
            headers=headers,
        )
        assert r.status_code == 200, r.text
        empty_data = r.json()
        assert empty_data["answer"] == NO_CONTEXT_ANSWER, empty_data
        assert empty_data["sources"] == []
        print("6. 空库问答 -> 固定话术、无来源")
        await client.delete(
            f"/api/v1/knowledge-bases/{empty_kb}", headers=headers
        )

        # 7. 不存在的知识库 -> 404
        r = await client.post(
            "/api/v1/knowledge-bases/999999/chat",
            json={"question": "x"},
            headers=headers,
        )
        assert r.status_code == 404, r.text
        print("7. 不存在知识库 -> 404")

        # 8. 空问题 -> 422
        r = await client.post(
            f"/api/v1/knowledge-bases/{kb_id}/chat",
            json={"question": ""},
            headers=headers,
        )
        assert r.status_code == 422, r.text
        print("8. 空 question -> 422")

        # 9. 清理
        r = await client.delete(
            f"/api/v1/knowledge-bases/{kb_id}", headers=headers
        )
        assert r.status_code == 204, r.text
        print("9. 清理完成")

        print("\n全部检查通过 ✅")


if __name__ == "__main__":
    asyncio.run(main())
