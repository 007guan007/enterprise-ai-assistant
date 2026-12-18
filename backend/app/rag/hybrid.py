import math
import re
from collections import Counter

# 英文/数字词元（保留制度编号如 FIN-2026-02、金额 550 等完整标识）
_ALNUM_PATTERN = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")
# 连续中文片段
_CJK_PATTERN = re.compile(r"[\u4e00-\u9fff]+")


def tokenize(text: str) -> list[str]:
    """轻量中英文混合分词器（零外部依赖）。

    - 英文与数字：转小写后保留完整词元（如 fin-2026-02、550、pending），
      解决纯向量检索对编号、代码、数字不敏感的问题。
    - 中文：同时提取单字（unigram）与相邻二字词（bigram），
      兼顾短词召回与词组精确度（如“年假”“报销”“住宿”“标准”）。
    """

    lowered = text.lower()
    tokens: list[str] = _ALNUM_PATTERN.findall(lowered)

    for segment in _CJK_PATTERN.findall(lowered):
        # 对齐标准 CJK Bigram：长度 >= 2 只切相邻二字词，避免单字（如“超导”撞“不超过”）引发误匹配；
        # 孤立单字（如“第 1 页”中的“第”“页”）才保留单字
        if len(segment) == 1:
            tokens.append(segment)
        else:
            tokens.extend(
                segment[i : i + 2] for i in range(len(segment) - 1)
            )

    return tokens


def normalize_dense_hits(dense_hits: list[dict]) -> list[dict]:
    """把 Milvus search() 的嵌套返回结构统一为扁平候选字典，便于与 BM25 路合并。"""

    candidates: list[dict] = []
    for hit in dense_hits:
        entity = hit["entity"]
        candidates.append(
            {
                "id": hit["id"],
                "text": entity["text"],
                "doc_id": entity["doc_id"],
                "chunk_index": entity.get("chunk_index", 0),
                "metadata": entity.get("metadata") or {},
                "score": float(hit["distance"]),
            }
        )
    return candidates


def bm25_search(
    query: str,
    chunks: list[dict],
    limit: int = 15,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[dict]:
    """基于 Okapi BM25 算法对知识库分块做关键词相关性打分，返回前 limit 条命中结果。

    公式：score(q, d) = sum_{t in q} IDF(t) * (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / avgdl))
    其中 IDF 加 +1 保证小语料库下权重恒为非负，避免高频词出现负分。
    """

    query_tokens = set(tokenize(query))
    if not query_tokens or not chunks:
        return []

    doc_counters: list[Counter[str]] = []
    doc_lengths: list[int] = []
    doc_freq: Counter[str] = Counter()

    for chunk in chunks:
        tokens = tokenize(chunk.get("text", ""))
        counter = Counter(tokens)
        doc_counters.append(counter)
        doc_lengths.append(len(tokens))
        # 统计每个词在多少个分块中出现过（文档频率 DF）
        for term in counter:
            doc_freq[term] += 1

    total_docs = len(chunks)
    avg_dl = sum(doc_lengths) / total_docs if total_docs else 0.0
    if avg_dl == 0.0:
        return []

    scored: list[dict] = []
    for chunk, counter, dl in zip(chunks, doc_counters, doc_lengths):
        score = 0.0
        for term in query_tokens:
            tf = counter.get(term, 0)
            if tf == 0:
                continue
            df = doc_freq[term]
            # 标准 BM25+ 平滑 IDF，小库场景不会出现负权重
            idf = math.log((total_docs - df + 0.5) / (df + 0.5) + 1.0)
            denom = tf + k1 * (1.0 - b + b * dl / avg_dl)
            score += idf * (tf * (k1 + 1.0)) / denom

        if score > 0.0:
            scored.append(
                {
                    "id": chunk["id"],
                    "text": chunk["text"],
                    "doc_id": chunk["doc_id"],
                    "chunk_index": chunk.get("chunk_index", 0),
                    "metadata": chunk.get("metadata") or {},
                    "score": score,
                }
            )

    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:limit]


def rrf_fuse(
    dense_candidates: list[dict],
    bm25_candidates: list[dict],
    limit: int = 12,
    k: int = 60,
) -> list[dict]:
    """倒数排名融合（Reciprocal Rank Fusion）：合并向量路与 BM25 路候选并按 id 去重。

    向量相似度在 [0, 1]，BM25 分数无固定上界，直接相加会被 BM25 主导；
    RRF 只依赖各自排名位置 1 / (k + rank)，天然消除量纲差异，两路都靠前的片段得分最高。
    """

    rrf_scores: dict[str, float] = {}
    items_by_id: dict[str, dict] = {}

    for ranked_list in (dense_candidates, bm25_candidates):
        for rank, item in enumerate(ranked_list, start=1):
            chunk_id = str(item["id"])
            rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + 1.0 / (k + rank)
            if chunk_id not in items_by_id:
                items_by_id[chunk_id] = item

    fused = [
        {**items_by_id[chunk_id], "score": score}
        for chunk_id, score in rrf_scores.items()
    ]
    fused.sort(key=lambda item: item["score"], reverse=True)
    return fused[:limit]
