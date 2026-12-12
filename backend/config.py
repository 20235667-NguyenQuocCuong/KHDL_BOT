"""
Configuration module - loads environment variables and app settings.
"""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
FAISS_PATH = os.getenv("FAISS_PATH", str(BASE_DIR / "faiss_data"))

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

CRAWLER_INTERVAL_MINUTES = int(os.getenv("CRAWLER_INTERVAL_MINUTES", "60"))

# Local embedding model (sentence-transformers, runs offline after first download).
# Changing the model changes the vector dimension -> delete faiss_data/ and re-crawl.
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
# E5 models expect "query: " / "passage: " prefixes; set both to "" for models like BAAI/bge-m3.
EMBEDDING_QUERY_PREFIX = os.getenv("EMBEDDING_QUERY_PREFIX", "query: ")
EMBEDDING_PASSAGE_PREFIX = os.getenv("EMBEDDING_PASSAGE_PREFIX", "passage: ")
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "32"))

# Primary LLM (OpenAI-compatible API). If GEMINI_API_KEY is set, use Gemini;
# otherwise fall back to OpenAI with OPENAI_API_KEY.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
if GEMINI_API_KEY:
    LLM_API_KEY = GEMINI_API_KEY
    LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai/")
    LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.8-flash")
    # Tried in order when the primary model fails (e.g. 503 high demand / timeout).
    _default_backups = "gemini-flash-latest,gemini-flash-lite-latest"
else:
    LLM_API_KEY = OPENAI_API_KEY
    LLM_BASE_URL = os.getenv("LLM_BASE_URL") or None
    LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")
    _default_backups = ""
LLM_BACKUP_MODELS = [
    m.strip() for m in os.getenv("LLM_BACKUP_MODELS", _default_backups).split(",") if m.strip()
]
LLM_MODELS = [LLM_MODEL] + [m for m in LLM_BACKUP_MODELS if m != LLM_MODEL]
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "25"))
LLM_FALLBACK_MODEL = "claude-3-5-haiku-20241022"
LLM_MAX_TOKENS = 2048
LLM_TEMPERATURE = 0.3

# Query preprocessing & hallucination guard
GUARD_ENABLED = os.getenv("GUARD_ENABLED", "true").lower() == "true"
# Tuned for multilingual-e5-base: off-topic queries score ~0.80-0.81, on-topic ~0.85+.
# (Was 0.35 for OpenAI text-embedding-3-small.) Re-tune if EMBEDDING_MODEL changes.
GUARD_MIN_SIMILARITY = float(os.getenv("GUARD_MIN_SIMILARITY", "0.83"))
QUERY_NORMALIZE_DIACRITICS = os.getenv("QUERY_NORMALIZE_DIACRITICS", "false").lower() == "true"

CHUNK_SIZE = 300         # approximate tokens per chunk
CHUNK_OVERLAP = 50       # overlap tokens between chunks

SIMPLE_TOP_K = 8
MULTI_TOP_K = 20
SIMILARITY_THRESHOLD = 0.15  # Lowered from 0.25 to capture more relevant chunks

# Reranker settings
RERANKER_ENABLED = os.getenv("RERANKER_ENABLED", "true").lower() == "true"
SIMPLE_RETRIEVAL_TOP_K = 30   # Retrieve more chunks before reranking
MULTI_RETRIEVAL_TOP_K = 50
SIMPLE_FINAL_TOP_K = 8
MULTI_FINAL_TOP_K = 20
RERANKER_THRESHOLD = float(os.getenv("RERANKER_THRESHOLD", "0.1"))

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

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FORMAT = "%(asctime)s | %(name)-18s | %(levelname)-7s | %(message)s"
LOG_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging() -> None:
    """Configure root logger once at application startup."""
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL, logging.INFO),
        format=LOG_FORMAT,
        datefmt=LOG_DATE_FORMAT,
    )
