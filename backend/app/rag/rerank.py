import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

# Rerank 外部 HTTP 请求超时时间（秒），超时后自动降级回粗排结果
RERANK_TIMEOUT_SECONDS = 15.0


async def rerank_candidates(
    query: str,
    candidates: list[dict],
    top_k: int,
    score_threshold: float | None = None,
) -> list[dict]:
    """调用阿里云百炼 gte-rerank 对粗排候选片段做 Cross-Encoder 精排与阈值过滤。

    设计要点：
    1. 直接复用现有 ALIYUN_API_KEY，通过 httpx 异步请求，不阻塞事件循环。
    2. return_documents=False 只回传下标与得分，省流量且保留本地候选的完整元数据。
    3. 平滑降级：当未启用 Rerank、未配置密钥或接口超时/报错时，直接返回原粗排前 top_k，
       且降级时不套用 Rerank 阈值（因为 RRF 分数量级在 0.01~0.03，与 Rerank 的 0~1 不同）。
    """

    if not candidates:

        return []

    if not settings.ENABLE_RERANK or not settings.ALIYUN_API_KEY:
        return candidates[:top_k]

    threshold = (
        settings.RERANK_SCORE_THRESHOLD
        if score_threshold is None
        else score_threshold
    )

    payload = {
        "model": settings.RERANK_MODEL,
        "input": {
            "query": query,
            "documents": [item["text"] for item in candidates],
        },
        "parameters": {
            "return_documents": False,
            "top_n": top_k,
        },
    }
    headers = {
        "Authorization": f"Bearer {settings.ALIYUN_API_KEY}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=RERANK_TIMEOUT_SECONDS) as client:
            response = await client.post(
                settings.RERANK_API_URL,
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()

        results = data.get("output", {}).get("results", [])
        reranked: list[dict] = []
        for item in results:
            idx = item["index"]
            score = float(item["relevance_score"])
            # 低于相关性阈值的噪声片段直接过滤，避免无关上下文干扰大模型
            if score < threshold:
                continue
            if 0 <= idx < len(candidates):
                reranked.append({**candidates[idx], "score": score})

        return reranked[:top_k]

    except Exception as exc:
        logger.warning("百炼 Rerank 调用失败，自动降级返回粗排结果: %s", exc)
        return candidates[:top_k]
