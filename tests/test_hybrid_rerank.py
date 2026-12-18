"""RAG 混合检索（BM25 + RRF）与百炼 Rerank 精排/降级单元测试（零外部网络依赖）。"""

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.rag.hybrid import (
    bm25_search,
    normalize_dense_hits,
    rrf_fuse,
    tokenize,
)
from app.rag.rerank import rerank_candidates


SAMPLE_CHUNKS = [
    {
        "id": "1_0",
        "text": "制度编号：FIN-2026-02，一线城市北京上海广州深圳差旅住宿上限 550 元/晚。",
        "doc_id": 1,
        "chunk_index": 0,
        "metadata": {"filename": "差旅与费用报销规范.pdf", "page": 1},
    },
    {
        "id": "1_1",
        "text": "工作日加班至 20:30 及以后可报销加班晚餐，标准为每人每餐不超过 50 元。",
        "doc_id": 1,
        "chunk_index": 1,
        "metadata": {"filename": "差旅与费用报销规范.pdf", "page": 2},
    },
    {
        "id": "2_0",
        "text": "入职满 1 年不满 10 年的正式员工，每年享有 10 天带薪年假。",
        "doc_id": 2,
        "chunk_index": 0,
        "metadata": {"filename": "员工请假与年假制度.md", "page": None, "h1": "年假制度"},
    },
]


def test_tokenize_preserves_code_and_chinese_bigrams():
    """英文/数字编号应完整保留，中文应切出单字与相邻二字词"""

    tokens = tokenize("FIN-2026-02 上海住宿 550")
    assert "fin-2026-02" in tokens
    assert "550" in tokens
    assert "上海" in tokens
    assert "住宿" in tokens


def test_normalize_dense_hits_flattens_milvus_shape():
    """Milvus 嵌套返回应拍平为与 BM25 一致的候选格式"""

    milvus_hits = [
        {
            "id": "1_0",
            "distance": 0.82,
            "entity": {
                "text": "上海住宿上限 550 元/晚",
                "doc_id": 1,
                "chunk_index": 0,
                "metadata": {"filename": "差旅.pdf", "page": 1},
            },
        }
    ]
    normalized = normalize_dense_hits(milvus_hits)
    assert len(normalized) == 1
    assert normalized[0]["id"] == "1_0"
    assert normalized[0]["score"] == 0.82
    assert normalized[0]["text"] == "上海住宿上限 550 元/晚"
    assert normalized[0]["metadata"]["page"] == 1


def test_bm25_search_hits_exact_code_and_ranks_relevant_first():
    """精确制度编号与关键词应命中对应分块并排在首位"""

    results = bm25_search("FIN-2026-02 上海住宿 550", SAMPLE_CHUNKS, limit=5)
    assert len(results) >= 1
    assert results[0]["id"] == "1_0"
    assert results[0]["score"] > 0


def test_bm25_search_empty_when_no_term_matches():
    """完全无关的查询词不应返回任何命中"""

    results = bm25_search("量子计算机超导芯片", SAMPLE_CHUNKS, limit=5)
    assert results == []


def test_rrf_fuse_boosts_dual_hit_and_deduplicates():
    """两路同时命中的候选应按 RRF 反超单路第 1 名，并按 id 去重"""

    dense = [
        {**SAMPLE_CHUNKS[1], "score": 0.85},  # 向量第 1（仅向量命中）
        {**SAMPLE_CHUNKS[0], "score": 0.78},  # 向量第 2（双路命中）
    ]
    bm25 = [
        {**SAMPLE_CHUNKS[2], "score": 9.5},   # BM25 第 1（仅 BM25 命中）
        {**SAMPLE_CHUNKS[0], "score": 7.2},   # BM25 第 2（双路命中）
    ]

    fused = rrf_fuse(dense, bm25, limit=5, k=60)
    ids = [item["id"] for item in fused]

    # 去重后共 3 条，且双路均排第 2 的 1_0 得分 2/62 > 单路第 1 的 1/61，稳居首位
    assert len(ids) == 3
    assert ids[0] == "1_0"
    assert len(set(ids)) == 3


@pytest.mark.anyio
async def test_rerank_candidates_sorts_and_filters_by_threshold():
    """Rerank 正常返回时应按新分重排、过滤低于阈值的噪声，且不修改原输入字典"""

    candidates = [
        {**SAMPLE_CHUNKS[0], "score": 0.03},
        {**SAMPLE_CHUNKS[1], "score": 0.02},
    ]

    fake_response = MagicMock()
    fake_response.raise_for_status = MagicMock()
    fake_response.json.return_value = {
        "output": {
            "results": [
                {"index": 1, "relevance_score": 0.88},
                {"index": 0, "relevance_score": 0.12},  # 低于阈值 0.25，应被过滤
            ]
        }
    }

    mock_client = AsyncMock()
    mock_client.post.return_value = fake_response
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with (
        patch("app.rag.rerank.settings.ENABLE_RERANK", True),
        patch("app.rag.rerank.settings.ALIYUN_API_KEY", "test-key"),
        patch("app.rag.rerank.httpx.AsyncClient", return_value=mock_client),
    ):
        result = await rerank_candidates(
            "加班餐费多少", candidates, top_k=5, score_threshold=0.25
        )

    assert len(result) == 1
    assert result[0]["id"] == "1_1"
    assert result[0]["score"] == 0.88
    # 验证未原地篡改原入参
    assert candidates[1]["score"] == 0.02


@pytest.mark.anyio
async def test_rerank_candidates_degrades_gracefully_on_http_error():
    """百炼 Rerank 超时或异常时应平滑降级返回原粗排前 top_k，不误滤空"""

    candidates = [
        {**SAMPLE_CHUNKS[0], "score": 0.032},
        {**SAMPLE_CHUNKS[1], "score": 0.016},
    ]

    mock_client = AsyncMock()
    mock_client.post.side_effect = httpx.ReadTimeout("timeout")
    mock_client.__aenter__.return_value = mock_client
    mock_client.__aexit__.return_value = None

    with (
        patch("app.rag.rerank.settings.ENABLE_RERANK", True),
        patch("app.rag.rerank.settings.ALIYUN_API_KEY", "test-key"),
        patch("app.rag.rerank.httpx.AsyncClient", return_value=mock_client),
    ):
        result = await rerank_candidates(
            "上海住宿标准", candidates, top_k=2, score_threshold=0.25
        )

    # 降级保留原顺序与 RRF 分数，不会被 0.25 阈值误杀
    assert [item["id"] for item in result] == ["1_0", "1_1"]
    assert result[0]["score"] == 0.032
