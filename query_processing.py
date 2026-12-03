"""
Xử lý câu hỏi trước khi tìm kiếm:
    1. Chuẩn hoá (normalize): bỏ khoảng trắng thừa, chữ thường, Unicode NFKC.
    2. Mở rộng truy vấn (query expansion): thêm biến thể có dấu / không dấu
       của các từ khoá trong multi_source_keywords.txt.
    3. Nhận diện ý định (intent): "simple" (hỏi 1 sự kiện) hay "multi_source"
       (tổng hợp, so sánh, top N ...).
    4. Tách số N trong câu hỏi dạng "top N".
"""

from __future__ import annotations

import logging
import re
import unicodedata

import config

logger = logging.getLogger("query")

_DEFAULT_KEYWORDS = [
    "tong hop", "tổng hợp", "tom tat", "tóm tắt", "so sanh", "so sánh",
    "nhieu bao", "nhiều báo", "tuan qua", "tuần qua", "thang qua", "tháng qua",
    "tong quan", "tổng quan", "diem tin", "điểm tin", "cac bao", "các báo",
    "cac nguon", "các nguồn", "phan tich", "phân tích",
]


def load_keywords() -> list[str]:
    """Đọc danh sách từ khoá "multi_source" (mỗi dòng 1 từ, dòng bắt đầu bằng # là chú thích)."""
    path = config.KEYWORDS_FILE
    if path.exists():
        with open(path, "r", encoding="utf-8-sig") as f:
            return [line.strip().lower() for line in f if line.strip() and not line.startswith("#")]
    return list(_DEFAULT_KEYWORDS)


MULTI_SOURCE_KEYWORDS = load_keywords()


# ---------------- 1. Chuẩn hoá ----------------

def normalize_query(query: str) -> str:
    """Chuẩn hoá câu hỏi để truy vấn ổn định."""
    if not query:
        return ""
    query = unicodedata.normalize("NFKC", query.strip().lower())
    query = re.sub(r"\s+", " ", query)
    if config.QUERY_NORMALIZE_DIACRITICS:
        query = query.replace("đ", "d")
    return query


def strip_diacritics(text: str) -> str:
    """Bỏ dấu tiếng Việt: "tổng hợp" -> "tong hop"."""
    if not text:
        return ""
    text = text.lower().replace("đ", "d")
    text = unicodedata.normalize("NFKD", text).encode("ASCII", "ignore").decode("ASCII")
    return re.sub(r"\s+", " ", text).strip()


# ---------------- 2. Mở rộng truy vấn ----------------

def _build_synonym_map(keywords: list[str]) -> dict[str, list[str]]:
    """Nhóm các từ khoá có cùng dạng không dấu. Chỉ giữ nhóm có từ 2 biến thể trở lên."""
    mapping: dict[str, set[str]] = {}
    for kw in keywords:
        norm = strip_diacritics(kw)
        if norm:
            mapping.setdefault(norm, set()).add(kw)
    return {norm: sorted(v) for norm, v in mapping.items() if len(v) > 1}


SYNONYM_MAP = _build_synonym_map(MULTI_SOURCE_KEYWORDS)


def _ngrams(tokens: list[str], max_n: int = 3) -> list[str]:
    return [" ".join(tokens[i:i + n]) for n in range(1, max_n + 1) for i in range(len(tokens) - n + 1)]


def expand_query(query: str) -> str:
    """Thêm các biến thể của từ khoá xuất hiện trong câu hỏi.

    Ví dụ: "tong hop tin the thao" -> "tong hop tin the thao tổng hợp".
    """
    tokens = query.split()
    if not tokens or not SYNONYM_MAP:
        return query
    lowered = query.lower()
    added: set[str] = set()
    for gram in _ngrams(tokens):
        for variant in SYNONYM_MAP.get(strip_diacritics(gram), []):
            if variant not in lowered:
                added.add(variant)
    if not added:
        return query
    expanded = query + " " + " ".join(sorted(added))
    logger.debug("Query expansion: '%s' -> '%s'", query, expanded)
    return expanded


# ---------------- 3. Ý định + top N ----------------

def extract_top_k(question: str) -> int | None:
    """Lấy N trong "top N" (1 <= N <= 50), không có thì trả None."""
    match = re.search(r"\btop\s*(\d+)\b", question.lower())
    if match:
        n = int(match.group(1))
        if 1 <= n <= 50:
            return n
    return None


def detect_intent(question: str) -> str:
    """'multi_source' nếu câu hỏi yêu cầu tổng hợp / xếp hạng, ngược lại 'simple'."""
    if extract_top_k(question) is not None:
        return "multi_source"
    q = question.lower()
    return "multi_source" if any(kw in q for kw in MULTI_SOURCE_KEYWORDS) else "simple"


def analyze(question: str) -> dict:
    """Chạy toàn bộ bước xử lý câu hỏi, trả về kết quả từng bước."""
    original = question.strip()
    normalized = normalize_query(original)
    expanded = expand_query(normalized)
    return {
        "original": original,
        "normalized": normalized,
        "expanded": expanded,
        "intent": detect_intent(original),
        "top_n": extract_top_k(original),
    }
