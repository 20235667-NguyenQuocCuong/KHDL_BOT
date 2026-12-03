"""
Cấu hình cho hệ thống chatbot tin tức RAG.
- Giai đoạn 1: thu thập dữ liệu (crawler) + tạo vector (embedding).
- Giai đoạn 2: xử lý câu hỏi, tìm kiếm ngữ nghĩa (retrieval) và rerank.
Phần sinh câu trả lời bằng LLM chưa có ở đây.
"""

import os
import logging
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent

# Nơi lưu FAISS index + metadata
FAISS_PATH = os.getenv("FAISS_PATH", str(BASE_DIR / "faiss_data"))

# ---------------- Embedding ----------------
# Model chạy local (sentence-transformers), tự tải về ở lần chạy đầu.
# Đổi model => đổi số chiều vector => phải xoá faiss_data/ và crawl lại.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
# Model E5 cần tiền tố "query: " / "passage: "; với BAAI/bge-m3 thì để rỗng.
EMBEDDING_QUERY_PREFIX = os.getenv("EMBEDDING_QUERY_PREFIX", "query: ")
EMBEDDING_PASSAGE_PREFIX = os.getenv("EMBEDDING_PASSAGE_PREFIX", "passage: ")
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "32"))

# ---------------- Chunking ----------------
CHUNK_SIZE = 300         # số token xấp xỉ mỗi chunk
CHUNK_OVERLAP = 50       # số token chồng lấn giữa 2 chunk liên tiếp

# ---------------- Truy vấn (Retrieval) ----------------
# Giai đoạn 2: lấy nhiều chunk ứng viên bằng FAISS, sau đó rerank để giữ lại ít chunk hơn.
# "simple": câu hỏi thông thường; "multi_source": câu hỏi tổng hợp/so sánh nhiều nguồn.
SIMPLE_RETRIEVAL_TOP_K = 30
MULTI_RETRIEVAL_TOP_K = 50
SIMPLE_FINAL_TOP_K = 8
MULTI_FINAL_TOP_K = 20
SIMPLE_THRESHOLD = 0.25   # ngưỡng cosine tối thiểu của chunk ứng viên
MULTI_THRESHOLD = 0.20
# Tuỳ chọn: bỏ dấu "đ" -> "d" khi chuẩn hoá câu hỏi
QUERY_NORMALIZE_DIACRITICS = os.getenv("QUERY_NORMALIZE_DIACRITICS", "false").lower() == "true"
KEYWORDS_FILE = BASE_DIR / "multi_source_keywords.txt"

# ---------------- Rerank (cross-encoder) ----------------
RERANKER_ENABLED = os.getenv("RERANKER_ENABLED", "true").lower() == "true"
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
RERANKER_THRESHOLD = float(os.getenv("RERANKER_THRESHOLD", "0.1"))

# ---------------- Chặn câu hỏi ngoài dữ liệu ----------------
# Nếu cosine của chunk tốt nhất < ngưỡng thì coi như không có dữ liệu liên quan.
# Đo trên index 49 chunk với multilingual-e5-base: câu hỏi đúng chủ đề 0.81-0.85,
# câu hỏi ngoài chủ đề (nấu ăn, thời tiết, âm nhạc...) 0.77-0.79.
# Đổi EMBEDDING_MODEL thì phải đo lại ngưỡng này.
GUARD_ENABLED = os.getenv("GUARD_ENABLED", "true").lower() == "true"
GUARD_MIN_SIMILARITY = float(os.getenv("GUARD_MIN_SIMILARITY", "0.80"))

# ---------------- Nguồn RSS ----------------
RSS_FEEDS = [
    # VnExpress
    {"url": "https://vnexpress.net/rss/khoa-hoc.rss",   "source": "VnExpress",  "category": "Cong nghe"},
    {"url": "https://vnexpress.net/rss/kinh-doanh.rss",  "source": "VnExpress",  "category": "Kinh te"},
    {"url": "https://vnexpress.net/rss/the-thao.rss",    "source": "VnExpress",  "category": "The thao"},
    {"url": "https://vnexpress.net/rss/the-gioi.rss",    "source": "VnExpress",  "category": "The gioi"},
    # Tuoi Tre
    {"url": "https://tuoitre.vn/rss/nhip-song-so.rss",  "source": "Tuoi Tre",   "category": "Cong nghe"},
    {"url": "https://tuoitre.vn/rss/kinh-doanh.rss",    "source": "Tuoi Tre",   "category": "Kinh te"},
    {"url": "https://tuoitre.vn/rss/the-thao.rss",      "source": "Tuoi Tre",   "category": "The thao"},
    {"url": "https://tuoitre.vn/rss/the-gioi.rss",      "source": "Tuoi Tre",   "category": "The gioi"},
    # Thanh Nien
    {"url": "https://thanhnien.vn/rss/cong-nghe.rss",    "source": "Thanh Nien", "category": "Cong nghe"},
    {"url": "https://thanhnien.vn/rss/kinh-te.rss",      "source": "Thanh Nien", "category": "Kinh te"},
    {"url": "https://thanhnien.vn/rss/the-thao.rss",     "source": "Thanh Nien", "category": "The thao"},
    {"url": "https://thanhnien.vn/rss/the-gioi.rss",     "source": "Thanh Nien", "category": "The gioi"},
]

# Giới hạn số bài mỗi feed (0 = không giới hạn). Dùng để demo nhanh.
MAX_ARTICLES_PER_FEED = int(os.getenv("MAX_ARTICLES_PER_FEED", "0"))

# ---------------- Logging ----------------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FORMAT = "%(asctime)s | %(name)-10s | %(levelname)-7s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging() -> None:
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL, logging.INFO),
        format=LOG_FORMAT,
        datefmt=LOG_DATE_FORMAT,
    )
