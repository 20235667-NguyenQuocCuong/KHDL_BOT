"""
Tìm kiếm ngữ nghĩa (dense retrieval) trên FAISS index đã tạo ở giai đoạn 1.

    câu hỏi --(embedding "query: ")--> vector q (chuẩn hoá L2)
    FAISS IndexFlatIP: điểm = <q, v> = cosine(q, v) vì mọi vector đều có độ dài 1
    -> lấy top_k chunk có cosine cao nhất, bỏ chunk dưới ngưỡng threshold.

Khi có lọc theo nguồn báo / chuyên mục, chỉ tính cosine trên tập chunk thoả điều kiện
(brute-force bằng phép nhân ma trận), vì IndexFlatIP không hỗ trợ lọc theo metadata.
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

import faiss_embedder as fe

logger = logging.getLogger("retriever")


def _filter_indices(sources: Optional[list[str]], categories: Optional[list[str]]) -> list[int]:
    return [
        i for i, m in enumerate(fe._metadatas)
        if (not sources or m.get("source") in sources)
        and (not categories or m.get("category") in categories)
    ]


def retrieve(
    query: str,
    top_k: int = 8,
    sources: Optional[list[str]] = None,
    categories: Optional[list[str]] = None,
    threshold: float = 0.0,
) -> list[dict]:
    """Trả về danh sách chunk liên quan nhất, sắp xếp theo cosine giảm dần.

    Mỗi phần tử: {"id", "document", "metadata", "similarity"}.
    """
    fe.init_index()
    if fe._index is None or not fe._documents:
        logger.warning("FAISS index đang trống, chưa có gì để tìm")
        return []

    q = fe.embed_query(query)  # (1, dim), đã chuẩn hoá

    with fe.lock:  # tránh đọc đúng lúc luồng crawl định kỳ đang ghi
        total = len(fe._documents)
        if fe._index is None or total == 0:
            return []
        if sources or categories:
            candidates = _filter_indices(sources, categories)
            if not candidates:
                logger.info("Không có chunk nào khớp bộ lọc sources=%s categories=%s", sources, categories)
                return []
            vectors = np.vstack([fe._index.reconstruct(i) for i in candidates]).astype(np.float32)
            sims = (vectors @ q.T).ravel()
            order = np.argsort(-sims)[: min(top_k, len(candidates))]
            ids = [candidates[j] for j in order]
            scores = sims[order]
        else:
            scores, idx = fe._index.search(q, min(top_k, total))
            ids, scores = idx[0].tolist(), scores[0]

        results = []
        for i, s in zip(ids, scores):
            if i < 0 or float(s) < threshold:
                continue
            results.append({
                "id": int(i),
                "document": fe._documents[i],
                "metadata": fe._metadatas[i],
                "similarity": round(float(s), 4),
            })

    logger.info(
        "Retrieve: %d/%d chunk vượt ngưỡng %.2f | q=%.60s",
        len(results), len(ids), threshold, query,
    )
    return results
