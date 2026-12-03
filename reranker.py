"""
Rerank bằng cross-encoder.

Bi-encoder (embedding) mã hoá câu hỏi và đoạn văn riêng rẽ nên nhanh nhưng kém chính xác.
Cross-encoder đưa cặp (câu hỏi, đoạn văn) vào cùng một mô hình Transformer và cho ra
một điểm liên quan, chính xác hơn nhưng chậm, nên chỉ dùng để sắp xếp lại vài chục
chunk ứng viên mà retriever đã lấy ra.

Điểm thô của cross-encoder không bị chặn trong [0, 1], nên được chuẩn hoá min-max
về [0, 1] trong phạm vi các chunk ứng viên của câu hỏi đó.
"""

from __future__ import annotations

import logging

import numpy as np

import config

logger = logging.getLogger("reranker")

_model = None


def _load_model():
    """Nạp cross-encoder ở lần gọi đầu (tự tải từ HuggingFace)."""
    global _model
    if _model is None:
        from sentence_transformers import CrossEncoder
        logger.info("Loading reranker model '%s'...", config.RERANKER_MODEL)
        _model = CrossEncoder(config.RERANKER_MODEL)
        logger.info("Reranker model loaded")
    return _model


def _minmax(scores: np.ndarray) -> np.ndarray:
    if scores.size == 0 or (scores.min() >= 0.0 and scores.max() <= 1.0):
        return scores
    lo, hi = scores.min(), scores.max()
    if hi > lo:
        return (scores - lo) / (hi - lo)
    return np.ones_like(scores) if hi > 0 else np.zeros_like(scores)


def rerank_chunks(
    query: str,
    chunks: list[dict],
    top_k: int = 8,
    threshold: float = 0.0,
) -> list[dict]:
    """Chấm điểm lại các chunk và trả về top_k chunk tốt nhất.

    Mỗi chunk trả về có thêm:
        rerank_score      điểm đã chuẩn hoá [0, 1] (dùng để sắp xếp)
        rerank_score_raw  điểm thô của cross-encoder
    Trường "similarity" (cosine của retriever) được giữ nguyên để so sánh.
    """
    if not chunks:
        return []
    try:
        model = _load_model()
        raw = np.asarray(model.predict([(query, c["document"]) for c in chunks]), dtype=np.float32)
    except Exception as exc:
        logger.error("Reranker lỗi (%s), giữ nguyên thứ tự của retriever", exc)
        return chunks[:top_k]

    norm = _minmax(raw)
    scored = [
        {**c, "rerank_score": round(float(s), 4), "rerank_score_raw": round(float(r), 4)}
        for c, s, r in zip(chunks, norm, raw)
        if float(s) >= threshold
    ]
    scored.sort(key=lambda c: c["rerank_score"], reverse=True)
    result = scored[:top_k]
    logger.info(
        "Rerank: %d chunk, %d vượt ngưỡng %.2f, trả về %d",
        len(chunks), len(scored), threshold, len(result),
    )
    return result
