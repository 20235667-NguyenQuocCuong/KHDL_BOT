"""
Pipeline hỏi đáp RAG đầy đủ:

    câu hỏi + session_id
      -> search.search()            (giai đoạn 2) phân tích câu hỏi, FAISS, guard, rerank
      -> không có chunk liên quan?  trả lời "không tìm thấy", KHÔNG gọi LLM
      -> prompts.build_messages()   system prompt + lịch sử hội thoại + context + câu hỏi
      -> llm.generate[_stream]()    sinh câu trả lời có dẫn nguồn
      -> lưu lượt hỏi-đáp vào lịch sử của session

Hai chế độ trả về:
    chat()         trả về ChatResponse một lần
    chat_stream()  trả về từng sự kiện SSE:  data: {"token": "..."}  ...  data: {"done": {...}}
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from typing import Iterator

import config
import llm
import prompts
from models import ChatRequest, ChatResponse, SourceInfo
from search import search

logger = logging.getLogger("chatbot")


# ---------------- Lịch sử hội thoại (lưu trong bộ nhớ) ----------------

_sessions: dict[str, dict] = {}   # session_id -> {"history": [...], "last_access": float}
_sessions_lock = threading.Lock()


def _cleanup_sessions(now: float) -> None:
    expired = [sid for sid, s in _sessions.items() if now - s["last_access"] > config.SESSION_MAX_AGE_SECONDS]
    for sid in expired:
        del _sessions[sid]


def get_history(session_id: str) -> list[dict]:
    with _sessions_lock:
        _cleanup_sessions(time.time())
        session = _sessions.get(session_id)
        return list(session["history"]) if session else []


def save_turn(session_id: str, question: str, answer: str) -> None:
    with _sessions_lock:
        session = _sessions.setdefault(session_id, {"history": [], "last_access": 0.0})
        session["history"].append({"question": question, "answer": answer})
        session["history"] = session["history"][-config.SESSION_MAX_TURNS:]
        session["last_access"] = time.time()


def clear_session(session_id: str) -> bool:
    with _sessions_lock:
        return _sessions.pop(session_id, None) is not None


def session_count() -> int:
    with _sessions_lock:
        _cleanup_sessions(time.time())
        return len(_sessions)


# ---------------- Pipeline ----------------

def _prepare(request: ChatRequest) -> dict:
    """Tìm kiếm + dựng prompt. Dùng chung cho chat() và chat_stream()."""
    question = request.question.strip()
    session_id = request.session_id or str(uuid.uuid4())
    result = search(
        question,
        sources=request.filters.sources or None,
        categories=request.filters.categories or None,
    )
    q = result["query"]
    logger.info(
        "Chat | session=%s | intent=%s | candidates=%d | final=%d | guarded=%s | q=%.80s",
        session_id[:8], q["intent"], result["num_candidates"], len(result["chunks"]),
        result["guarded"], question,
    )
    messages = None
    if result["found"]:
        messages = prompts.build_messages(
            question, result["chunks"], q["intent"], get_history(session_id), top_n=q["top_n"],
        )
    return {
        "question": question,
        "session_id": session_id,
        "intent": q["intent"],
        "found": result["found"],
        "sources": [SourceInfo(**{k: s[k] for k in SourceInfo.model_fields}) for s in result["sources"]],
        "messages": messages,
    }


def chat(request: ChatRequest) -> ChatResponse:
    p = _prepare(request)
    model = None
    if p["found"]:
        answer, model = llm.generate(p["messages"])
    else:
        answer = prompts.NOT_FOUND_ANSWER
    if model or not p["found"]:  # không lưu thông báo lỗi (thiếu key, LLM quá tải) vào lịch sử
        save_turn(p["session_id"], p["question"], answer)
    return ChatResponse(
        answer=answer,
        sources=p["sources"],
        intent=p["intent"],
        session_id=p["session_id"],
        found=p["found"],
        model=model,
    )


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def chat_stream(request: ChatRequest) -> Iterator[str]:
    session_id = request.session_id or str(uuid.uuid4())
    try:
        p = _prepare(request.model_copy(update={"session_id": session_id}))
        used: dict = {}
        parts: list[str] = []
        if p["found"]:
            for token in llm.generate_stream(p["messages"], used):
                parts.append(token)
                yield _sse({"token": token})
        else:
            parts.append(prompts.NOT_FOUND_ANSWER)
            yield _sse({"token": prompts.NOT_FOUND_ANSWER})
        answer = "".join(parts)
        if used.get("model") or not p["found"]:
            save_turn(session_id, p["question"], answer)
        yield _sse({"done": {
            "answer": answer,
            "sources": [s.model_dump() for s in p["sources"]],
            "intent": p["intent"],
            "session_id": session_id,
            "found": p["found"],
            "model": used.get("model"),
        }})
    except Exception as exc:
        logger.error("Chat stream lỗi: %s", exc, exc_info=True)
        msg = "Xin lỗi, đã xảy ra lỗi hệ thống. Vui lòng thử lại sau."
        yield _sse({"token": msg})
        yield _sse({"done": {"answer": msg, "sources": [], "intent": "simple",
                             "session_id": session_id, "found": False, "model": None}})
