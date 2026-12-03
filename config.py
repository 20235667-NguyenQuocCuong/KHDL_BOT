"""
Cấu hình cho hệ thống chatbot tin tức RAG.
- Giai đoạn 1: thu thập dữ liệu (crawler) + tạo vector (embedding).
- Giai đoạn 2: xử lý câu hỏi, tìm kiếm ngữ nghĩa (retrieval) và rerank.
- Giai đoạn 3: sinh câu trả lời bằng LLM, lịch sử hội thoại, crawl định kỳ.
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

# ---------------- LLM sinh câu trả lời ----------------
# Gọi qua API tương thích OpenAI. Có GEMINI_API_KEY thì dùng Gemini (key miễn phí tại
# https://aistudio.google.com/apikey), không có thì dùng OpenAI với OPENAI_API_KEY.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
if GEMINI_API_KEY:
    LLM_API_KEY = GEMINI_API_KEY
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.8-flash")
    _default_backups = "gemini-flash-latest,gemini-flash-lite-latest"
else:
    LLM_API_KEY = OPENAI_API_KEY
    LLM_BASE_URL = os.getenv("LLM_BASE_URL") or None
    LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
    _default_backups = ""
# Model dự phòng, thử lần lượt khi model chính lỗi (quá tải 503, hết hạn mức, timeout...)
LLM_BACKUP_MODELS = [
    m.strip() for m in os.getenv("LLM_BACKUP_MODELS", _default_backups).split(",") if m.strip()
]
LLM_MODELS = [LLM_MODEL] + [m for m in LLM_BACKUP_MODELS if m != LLM_MODEL]
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "25"))
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "2048"))
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.3"))

# ---------------- Lịch sử hội thoại ----------------
SESSION_MAX_AGE_SECONDS = 3600   # phiên không dùng quá 1 giờ thì xoá
SESSION_MAX_TURNS = 3            # chỉ đưa 3 lượt hỏi-đáp gần nhất vào prompt

# ---------------- Crawl định kỳ ----------------
# APScheduler chạy trong tiến trình server: chỉ hoạt động khi server đang bật.
CRAWLER_ENABLED = os.getenv("CRAWLER_ENABLED", "true").lower() == "true"
CRAWLER_INTERVAL_MINUTES = int(os.getenv("CRAWLER_INTERVAL_MINUTES", "60"))
CRAWL_ON_STARTUP = os.getenv("CRAWL_ON_STARTUP", "false").lower() == "true"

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
