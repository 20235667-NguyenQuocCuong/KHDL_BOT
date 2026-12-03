"""
Pipeline tìm kiếm của giai đoạn 2 (phần "R" trong RAG):

    câu hỏi
      -> query_processing.analyze()   chuẩn hoá, mở rộng, nhận diện ý định
      -> retriever.retrieve()         FAISS lấy top 30 (simple) / 50 (multi_source) ứng viên
      -> guard                        cosine cao nhất < GUARD_MIN_SIMILARITY => coi như không có dữ liệu
      -> reranker.rerank_chunks()     cross-encoder giữ lại top 8 / 20
      -> danh sách nguồn (bỏ trùng URL)

Kết quả của search() là đầu vào cho bước sinh câu trả lời bằng LLM ở giai đoạn sau.
"""

from __future__ import annotations

import logging
import time
from typing import Optional

import config
import query_processing as qp
from reranker import rerank_chunks
from retriever import retrieve

logger = logging.getLogger("search")


def _params_for(intent: str, top_n: Optional[int]) -> tuple[int, int, float]:
    if intent == "multi_source":
        retrieval_k, final_k, threshold = (
            config.MULTI_RETRIEVAL_TOP_K, config.MULTI_FINAL_TOP_K, config.MULTI_THRESHOLD)
    else:
        retrieval_k, final_k, threshold = (
            config.SIMPLE_RETRIEVAL_TOP_K, config.SIMPLE_FINAL_TOP_K, config.SIMPLE_THRESHOLD)
    if top_n is not None:
        final_k = min(top_n, config.MULTI_FINAL_TOP_K)
    return retrieval_k, final_k, threshold


def unique_sources(chunks: list[dict]) -> list[dict]:
    """Danh sách bài báo nguồn (mỗi URL một lần, theo thứ tự xuất hiện)."""
    seen: set[str] = set()
    out = []
    for c in chunks:
        m = c["metadata"]
        if m.get("url") in seen:
            continue
        seen.add(m.get("url"))
        out.append({
            "title": m.get("title", ""),
            "url": m.get("url", ""),
            "source": m.get("source", ""),
            "category": m.get("category", ""),
            "published_at": m.get("published_at") or None,
            "similarity": c.get("similarity"),
            "rerank_score": c.get("rerank_score"),
        })
    return out


def search(
    question: str,
    sources: Optional[list[str]] = None,
    categories: Optional[list[str]] = None,
    use_reranker: Optional[bool] = None,
    top_k: Optional[int] = None,
    use_guard: Optional[bool] = None,
) -> dict:
    """Chạy pipeline tìm kiếm, trả về chunk cuối cùng kèm thông tin từng bước.

    top_k: ghi đè số chunk cuối cùng (mặc định theo intent).
    use_reranker / use_guard: None = theo config (RERANKER_ENABLED / GUARD_ENABLED).
    """
    use_reranker = config.RERANKER_ENABLED if use_reranker is None else use_reranker
    use_guard = config.GUARD_ENABLED if use_guard is None else use_guard
    q = qp.analyze(question)
    retrieval_k, final_k, threshold = _params_for(q["intent"], q["top_n"])
    if top_k:
        final_k = top_k
        retrieval_k = max(retrieval_k, top_k)

    t0 = time.time()
    candidates = retrieve(
        q["expanded"], top_k=retrieval_k, sources=sources, categories=categories, threshold=threshold,
    )
    t_retrieve = time.time() - t0

    top_similarity = candidates[0]["similarity"] if candidates else None
    guarded = bool(
        use_guard and candidates and top_similarity < config.GUARD_MIN_SIMILARITY
    )
    if guarded:
        logger.warning(
            "Guard: cosine cao nhất %.3f < %.3f, coi như không có dữ liệu liên quan",
            top_similarity, config.GUARD_MIN_SIMILARITY,
        )

    t1 = time.time()
    if guarded or not candidates:
        chunks = []
    elif use_reranker:
        chunks = rerank_chunks(q["expanded"], candidates, top_k=final_k, threshold=config.RERANKER_THRESHOLD)
    else:
        chunks = candidates[:final_k]
    t_rerank = time.time() - t1

    return {
        "query": q,
        "params": {
            "retrieval_top_k": retrieval_k,
            "final_top_k": final_k,
            "threshold": threshold,
            "reranker": use_reranker,
            "guard": use_guard,
            "guard_min_similarity": config.GUARD_MIN_SIMILARITY,
            "sources": sources or [],
            "categories": categories or [],
        },
        "num_candidates": len(candidates),
        "top_similarity": top_similarity,
        "guarded": guarded,
        "found": bool(chunks),
        "retrieve_seconds": round(t_retrieve, 3),
        "rerank_seconds": round(t_rerank, 3),
        "chunks": chunks,
        "sources": unique_sources(chunks),
    }
