"""
API kiểm thử hệ thống (dùng với Postman).
- Giai đoạn 1: Crawler + Embedding (endpoint 1-10)
- Giai đoạn 2: Xử lý câu hỏi + Tìm kiếm ngữ nghĩa + Rerank (endpoint 11-14)
- Giai đoạn 3: Hỏi đáp bằng LLM + lịch sử hội thoại + crawl định kỳ (endpoint 15-18)

Chạy:
    uvicorn server:app --reload --port 8000

Các endpoint:
    GET    /health                  kiểm tra server
    GET    /feeds                   danh sách RSS feed đang cấu hình
    POST   /crawl?limit=2           chỉ crawl, giữ kết quả trong bộ nhớ
    GET    /articles                xem các bài vừa crawl (chưa embed)
    POST   /embed                   embed các bài vừa crawl vào FAISS
    POST   /crawl-and-embed?limit=2 chạy cả pipeline
    GET    /stats                   thống kê FAISS index
    GET    /chunks?skip=0&limit=5   xem chunk đã lưu (kèm vector rút gọn)
    POST   /chunk-preview           thử chia chunk một đoạn văn bản bất kỳ
    DELETE /index                   xoá toàn bộ index
    POST   /query/analyze           chuẩn hoá, mở rộng câu hỏi, nhận diện ý định
    POST   /retrieve                chỉ tìm bằng FAISS (cosine), chưa rerank
    POST   /search                  pipeline đầy đủ: phân tích -> FAISS -> guard -> rerank
    POST   /search/compare          so sánh thứ hạng trước và sau rerank
    POST   /chat?stream=false       hỏi đáp RAG (stream=true: trả từng token dạng SSE)
    DELETE /chat/session/{id}       xoá lịch sử hội thoại của một session
    GET    /crawler/status          trạng thái crawl định kỳ
    POST   /crawler/run?limit=2     chạy ngay một lượt crawl + embed ở luồng nền
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Optional

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
sys.path.insert(0, str(Path(__file__).parent))

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

import chatbot
import config
import crawler
import faiss_embedder as fe
import llm
import query_processing as qp
import scheduler
from models import Article, ChatRequest, ChatResponse
from retriever import retrieve
from search import search

config.setup_logging()

app = FastAPI(
    title="KHDL_BOT - Chatbot tin tức RAG",
    description="Crawl tin tức, embedding vào FAISS, tìm kiếm ngữ nghĩa và hỏi đáp bằng LLM",
    version="3.0.0",
)

# Cho phép giao diện web (Vite dev server) gọi API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Bài đã crawl nhưng chưa embed
_pending: list[Article] = []


def _crawl(limit: Optional[int]) -> tuple[list[Article], float]:
    config.MAX_ARTICLES_PER_FEED = limit or 0
    t0 = time.time()
    articles = crawler.run_crawl()
    return articles, time.time() - t0


def _article_summary(a: Article) -> dict:
    return {
        "title": a.title,
        "url": a.url,
        "source": a.source,
        "category": a.category,
        "published_at": a.published_at.isoformat() if a.published_at else None,
        "content_length": len(a.content),
        "content_preview": a.content[:200],
    }


class ChunkPreviewRequest(BaseModel):
    text: str
    chunk_size: Optional[int] = None
    overlap: Optional[int] = None


class QueryRequest(BaseModel):
    question: str


class SearchRequest(BaseModel):
    question: str
    sources: list[str] = []
    categories: list[str] = []
    top_k: Optional[int] = None
    rerank: Optional[bool] = None        # None = theo RERANKER_ENABLED
    guard: Optional[bool] = None         # None = theo GUARD_ENABLED
    include_text: bool = True            # trả về nội dung chunk


def _require_question(q: str) -> str:
    if not q or not q.strip():
        raise HTTPException(400, "Câu hỏi không được để trống.")
    return q


def _require_index() -> None:
    fe.init_index()
    if not fe._documents:
        raise HTTPException(400, "Index đang trống. Gọi POST /crawl-and-embed trước.")


def _chunk_view(c: dict, rank: int, include_text: bool = True) -> dict:
    m = c["metadata"]
    item = {
        "rank": rank,
        "id": c["id"],
        "title": m.get("title"),
        "url": m.get("url"),
        "source": m.get("source"),
        "category": m.get("category"),
        "chunk_index": m.get("chunk_index"),
        "similarity": c.get("similarity"),
    }
    if "rerank_score" in c:
        item["rerank_score"] = c["rerank_score"]
        item["rerank_score_raw"] = c["rerank_score_raw"]
    if include_text:
        item["text"] = c["document"]
    return item


@app.on_event("startup")
def _startup() -> None:
    fe._load_state()
    scheduler.start()


@app.on_event("shutdown")
def _shutdown() -> None:
    scheduler.shutdown()


@app.get("/health")
def health():
    return {
        "status": "ok",
        "embedding_model": config.EMBEDDING_MODEL,
        "llm_configured": llm.is_configured(),
        "llm_models": config.LLM_MODELS,
        "crawler_enabled": config.CRAWLER_ENABLED,
    }


@app.get("/feeds")
def feeds():
    return {"total": len(config.RSS_FEEDS), "feeds": config.RSS_FEEDS}


@app.post("/crawl")
def crawl(
    limit: Optional[int] = Query(None, ge=1, description="Số bài tối đa mỗi feed"),
    clear_visited: bool = Query(False, description="Cho phép crawl lại các URL đã thấy"),
):
    global _pending
    if clear_visited:
        crawler._visited_urls.clear()
    articles, elapsed = _crawl(limit)
    _pending.extend(articles)
    return {
        "crawled": len(articles),
        "pending_total": len(_pending),
        "elapsed_seconds": round(elapsed, 2),
        "articles": [_article_summary(a) for a in articles],
    }


@app.get("/articles")
def articles(full: bool = Query(False, description="Trả về toàn bộ nội dung bài")):
    data = []
    for a in _pending:
        item = _article_summary(a)
        if full:
            item["content"] = a.content
        data.append(item)
    return {"pending_total": len(_pending), "articles": data}


@app.post("/embed")
def embed():
    global _pending
    if not _pending:
        raise HTTPException(400, "Chưa có bài nào. Gọi POST /crawl trước.")
    n_articles = len(_pending)
    t0 = time.time()
    fe.init_index()
    n_chunks = fe.embed_articles(_pending)
    elapsed = time.time() - t0
    _pending = []
    return {
        "articles_input": n_articles,
        "new_chunks": n_chunks,
        "elapsed_seconds": round(elapsed, 2),
        "stats": fe.get_stats(),
    }


@app.post("/crawl-and-embed")
def crawl_and_embed(
    limit: Optional[int] = Query(None, ge=1, description="Số bài tối đa mỗi feed"),
    reset: bool = Query(False, description="Xoá index cũ trước khi chạy"),
):
    if reset:
        fe.clear_index()
        crawler._visited_urls.clear()
    articles, t_crawl = _crawl(limit)
    t0 = time.time()
    fe.init_index()
    n_chunks = fe.embed_articles(articles) if articles else 0
    t_embed = time.time() - t0
    return {
        "crawled": len(articles),
        "new_chunks": n_chunks,
        "crawl_seconds": round(t_crawl, 2),
        "embed_seconds": round(t_embed, 2),
        "stats": fe.get_stats(),
    }


@app.get("/stats")
def stats():
    s = fe.get_stats()
    s["total_articles"] = len({m["url"] for m in fe._metadatas})
    s["vector_dim"] = fe._index.d if fe._index is not None else None
    s["pending_articles"] = len(_pending)
    return s


@app.get("/chunks")
def chunks(
    skip: int = Query(0, ge=0),
    limit: int = Query(5, ge=1, le=100),
    source: Optional[str] = Query(None, description="Lọc theo báo, vd: VnExpress"),
    vector_preview: int = Query(8, ge=0, le=1024, description="Số phần tử vector hiển thị"),
):
    if fe._index is None or not fe._documents:
        return {"total": 0, "items": []}
    idx = [i for i, m in enumerate(fe._metadatas) if not source or m.get("source") == source]
    items = []
    for i in idx[skip:skip + limit]:
        vec = fe._index.reconstruct(i)
        items.append({
            "id": i,
            **fe._metadatas[i],
            "text": fe._documents[i],
            "word_count": len(fe._documents[i].split()),
            "vector_preview": [round(float(x), 5) for x in vec[:vector_preview]],
            "vector_norm": round(float((vec ** 2).sum() ** 0.5), 5),
        })
    return {"total": len(idx), "skip": skip, "limit": limit, "items": items}


@app.post("/chunk-preview")
def chunk_preview(req: ChunkPreviewRequest):
    parts = fe._chunk_text(req.text, req.chunk_size, req.overlap)
    return {
        "input_words": len(req.text.split()),
        "num_chunks": len(parts),
        "chunks": [{"index": i, "word_count": len(c.split()), "text": c} for i, c in enumerate(parts)],
    }


@app.delete("/index")
def delete_index():
    global _pending
    fe.clear_index()
    crawler._visited_urls.clear()
    _pending = []
    return {"status": "cleared"}


# ======================= Giai đoạn 2: Retrieval =======================

@app.post("/query/analyze")
def query_analyze(req: QueryRequest):
    return qp.analyze(_require_question(req.question))


@app.post("/retrieve")
def retrieve_only(req: SearchRequest):
    """Chỉ dùng FAISS: embed câu hỏi rồi lấy top_k chunk có cosine cao nhất."""
    _require_question(req.question)
    _require_index()
    k = req.top_k or config.SIMPLE_FINAL_TOP_K
    t0 = time.time()
    chunks = retrieve(req.question, top_k=k, sources=req.sources or None, categories=req.categories or None)
    return {
        "question": req.question,
        "top_k": k,
        "elapsed_seconds": round(time.time() - t0, 3),
        "results": [_chunk_view(c, i + 1, req.include_text) for i, c in enumerate(chunks)],
    }


@app.post("/search")
def search_endpoint(req: SearchRequest):
    """Pipeline đầy đủ của giai đoạn 2."""
    _require_question(req.question)
    _require_index()
    res = search(
        req.question,
        sources=req.sources or None,
        categories=req.categories or None,
        use_reranker=req.rerank,
        top_k=req.top_k,
        use_guard=req.guard,
    )
    res["chunks"] = [_chunk_view(c, i + 1, req.include_text) for i, c in enumerate(res["chunks"])]
    return res


@app.post("/search/compare")
def search_compare(req: SearchRequest):
    """Cùng một câu hỏi: thứ hạng chỉ theo cosine và thứ hạng sau khi rerank (không áp dụng guard)."""
    _require_question(req.question)
    _require_index()
    kw = dict(sources=req.sources or None, categories=req.categories or None, use_guard=False)
    rr = search(req.question, use_reranker=True, top_k=req.top_k, **kw)
    final_k = rr["params"]["final_top_k"]
    # Lấy toàn bộ ứng viên theo cosine để biết thứ hạng ban đầu của từng chunk
    base = search(req.question, use_reranker=False, top_k=rr["params"]["retrieval_top_k"], **kw)
    base_rank = {c["id"]: i + 1 for i, c in enumerate(base["chunks"])}
    reranked = []
    for i, c in enumerate(rr["chunks"]):
        item = _chunk_view(c, i + 1, req.include_text)
        item["rank_before"] = base_rank.get(c["id"])  # thứ hạng theo cosine trong các ứng viên
        reranked.append(item)
    return {
        "query": rr["query"],
        "num_candidates": rr["num_candidates"],
        "top_similarity": rr["top_similarity"],
        "faiss_only": [_chunk_view(c, i + 1, req.include_text) for i, c in enumerate(base["chunks"][:final_k])],
        "faiss_rerank": reranked,
        "rerank_seconds": rr["rerank_seconds"],
    }


# ======================= Giai đoạn 3: Hỏi đáp + crawl định kỳ =======================

@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(
    req: ChatRequest,
    stream: bool = Query(False, description="Trả từng token dạng Server-Sent Events"),
):
    _require_question(req.question)
    if stream:
        return StreamingResponse(
            chatbot.chat_stream(req),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    return chatbot.chat(req)


@app.delete("/chat/session/{session_id}")
def delete_session(session_id: str):
    if not chatbot.clear_session(session_id):
        raise HTTPException(404, "Không tìm thấy session (có thể đã hết hạn).")
    return {"status": "cleared", "session_id": session_id}


@app.get("/crawler/status")
def crawler_status():
    return scheduler.status()


@app.post("/crawler/run")
def crawler_run(limit: Optional[int] = Query(None, ge=1, description="Số bài tối đa mỗi feed")):
    if not scheduler.run_in_background(limit):
        raise HTTPException(409, "Đang có một lượt crawl chạy, hãy đợi xong.")
    return {"status": "started", "limit": limit}
