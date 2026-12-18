"""RAG 离线对比评测脚本：纯向量基线 vs 混合检索 + 百炼 Rerank。

用法（在项目根目录或 backend 目录执行）：
    python -u backend/scripts/eval_rag.py
    python -u backend/scripts/eval_rag.py --kb-id 1
"""

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

from sqlalchemy import select

# 允许从任意工作目录直接运行脚本并导入 app.*
BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import AsyncSessionFactory  # noqa: E402
from app.models.document import Document  # noqa: E402
from app.models.knowledge_base import KnowledgeBase  # noqa: E402
from app.schemas.search import SearchResultItem  # noqa: E402
from app.services.search_service import search_service  # noqa: E402

DATASET_PATH = PROJECT_ROOT / "tests" / "eval_dataset.json"


def _normalize_text(text: str) -> str:
    """去除空白并转小写，避免“15 天”与“15天”或大小写差异导致误判"""

    return "".join(text.lower().split())


def _is_chunk_hit(
    item: SearchResultItem,
    expected_doc: str | None,
    expected_keywords: list[str],
) -> bool:
    """判断单条召回片段是否命中目标文档且包含全部核心事实关键词"""

    if expected_doc and item.filename != expected_doc:
        return False

    normalized_chunk = _normalize_text(item.text)
    return all(
        _normalize_text(kw) in normalized_chunk for kw in expected_keywords
    )


async def _resolve_kb_id(explicit_kb_id: int | None) -> tuple[int, str]:
    """查找目标知识库 ID（未指定时自动挑选包含已入库文档的第一个知识库）"""

    async with AsyncSessionFactory() as db:
        if explicit_kb_id is not None:
            kb = await db.get(KnowledgeBase, explicit_kb_id)
            if kb is None:
                raise RuntimeError(f"知识库 ID={explicit_kb_id} 不存在")
            return kb.id, kb.name

        stmt = (
            select(KnowledgeBase)
            .join(Document, Document.knowledge_base_id == KnowledgeBase.id)
            .where(Document.status == "success")
            .order_by(KnowledgeBase.id.asc())
            .limit(1)
        )
        kb = (await db.execute(stmt)).scalar_one_or_none()
        if kb is None:
            raise RuntimeError(
                "未找到包含已入库文档（status=success）的知识库，请先上传示例文档"
            )
        return kb.id, kb.name


async def evaluate_mode(
    kb_id: int,
    dataset: list[dict],
    *,
    label: str,
    use_hybrid: bool,
    use_rerank: bool,
    top_k: int = 5,
) -> dict:
    """按指定检索模式跑完整个测试集，汇总核心指标"""

    positive_total = 0
    hit_at_1 = 0
    recall_at_k = 0
    mrr_sum = 0.0

    negative_total = 0
    negative_blocked = 0
    negative_noise_chunks = 0

    latencies_ms: list[float] = []
    details: list[dict] = []

    async with AsyncSessionFactory() as db:
        for case in dataset:
            start = time.perf_counter()
            resp = await search_service.search(
                db,
                kb_id,
                case["query"],
                top_k=top_k,
                use_hybrid=use_hybrid,
                use_rerank=use_rerank,
            )
            elapsed_ms = (time.perf_counter() - start) * 1000
            latencies_ms.append(elapsed_ms)

            top1_score = resp.results[0].score if resp.results else 0.0

            if case["category"] == "negative":
                negative_total += 1
                negative_noise_chunks += len(resp.results)
                blocked = len(resp.results) == 0
                if blocked:
                    negative_blocked += 1
                details.append(
                    {
                        "id": case["id"],
                        "category": "negative",
                        "rank": 0 if blocked else -1,
                        "count": len(resp.results),
                        "top1_score": top1_score,
                    }
                )
            else:
                positive_total += 1
                first_hit_rank: int | None = None
                for rank, chunk in enumerate(resp.results, start=1):
                    if _is_chunk_hit(
                        chunk,
                        case["expected_doc"],
                        case["expected_keywords"],
                    ):
                        first_hit_rank = rank
                        break

                if first_hit_rank == 1:
                    hit_at_1 += 1
                if first_hit_rank is not None:
                    recall_at_k += 1
                    mrr_sum += 1.0 / first_hit_rank

                details.append(
                    {
                        "id": case["id"],
                        "category": case["category"],
                        "rank": first_hit_rank or 0,
                        "count": len(resp.results),
                        "top1_score": top1_score,
                    }
                )

    return {
        "label": label,
        "positive_total": positive_total,
        "hit_at_1": hit_at_1 / positive_total if positive_total else 0.0,
        "recall_at_k": recall_at_k / positive_total if positive_total else 0.0,
        "mrr": mrr_sum / positive_total if positive_total else 0.0,
        "negative_total": negative_total,
        "negative_block_rate": (
            negative_blocked / negative_total if negative_total else 0.0
        ),
        "avg_negative_noise": (
            negative_noise_chunks / negative_total if negative_total else 0.0
        ),
        "avg_latency_ms": sum(latencies_ms) / len(latencies_ms),
        "details": details,
    }


def _fmt_rank(item: dict) -> str:
    if item["category"] == "negative":
        return (
            "拦截(0条)"
            if item["count"] == 0
            else f"漏入{item['count']}条(top1={item['top1_score']:.3f})"
        )
    if item["rank"] == 0:
        return f"未命中(top1={item['top1_score']:.3f})"
    return f"Rank #{item['rank']} (top1={item['top1_score']:.3f})"


async def main() -> None:
    parser = argparse.ArgumentParser(description="RAG 检索对比评测脚本")
    parser.add_argument("--kb-id", type=int, default=None, help="指定知识库 ID")
    args = parser.parse_args()

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    kb_id, kb_name = await _resolve_kb_id(args.kb_id)
    print(f"评测目标知识库：#{kb_id}「{kb_name}」（共 {len(dataset)} 题）\n")

    baseline = await evaluate_mode(
        kb_id,
        dataset,
        label="纯向量基线 (Dense Only)",
        use_hybrid=False,
        use_rerank=False,
    )
    upgraded = await evaluate_mode(
        kb_id,
        dataset,
        label="混合检索 + Rerank (Hybrid+Rerank)",
        use_hybrid=True,
        use_rerank=True,
    )

    print("=== 逐题对比 ===")
    print(f"{'题号':<5} {'类别':<9} {'纯向量基线':<26} {'混合检索 + Rerank':<26}")
    print("-" * 70)
    for b_item, u_item in zip(baseline["details"], upgraded["details"]):
        print(
            f"{b_item['id']:<5} {b_item['category']:<9} "
            f"{_fmt_rank(b_item):<26} {_fmt_rank(u_item):<26}"
        )

    print("\n=== 汇总指标对比（可直接写入 README / 简历） ===")
    print(
        "| 指标 | 纯向量基线 | 混合检索 + Rerank |\n"
        "| --- | --- | --- |\n"
        f"| Hit@1（首位命中率） | {baseline['hit_at_1']:.1%} | {upgraded['hit_at_1']:.1%} |\n"
        f"| Recall@5（前 5 命中率） | {baseline['recall_at_k']:.1%} | {upgraded['recall_at_k']:.1%} |\n"
        f"| MRR（平均倒数排名） | {baseline['mrr']:.3f} | {upgraded['mrr']:.3f} |\n"
        f"| 负样本阈值拦截率 | {baseline['negative_block_rate']:.1%} | {upgraded['negative_block_rate']:.1%} |\n"
        f"| 负样本平均噪声条数 | {baseline['avg_negative_noise']:.2f} | {upgraded['avg_negative_noise']:.2f} |\n"
        f"| 平均检索耗时 | {baseline['avg_latency_ms']:.0f} ms | {upgraded['avg_latency_ms']:.0f} ms |"
    )


if __name__ == "__main__":
    asyncio.run(main())
