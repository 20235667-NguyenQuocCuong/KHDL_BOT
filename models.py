from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class Article(BaseModel):
    """Một bài báo sau khi crawl."""
    title: str
    content: str
    url: str
    source: str
    category: str
    published_at: Optional[datetime] = None
    crawled_at: datetime = Field(default_factory=datetime.utcnow)


# ---------------- Giai đoạn 3: hỏi đáp ----------------

class ChatFilters(BaseModel):
    sources: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    question: str
    filters: ChatFilters = Field(default_factory=ChatFilters)
    session_id: Optional[str] = None   # gửi lại session_id cũ để giữ lịch sử hội thoại


class SourceInfo(BaseModel):
    title: str
    url: str
    source: str
    category: str
    published_at: Optional[str] = None
    similarity: Optional[float] = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceInfo] = Field(default_factory=list)
    intent: str = "simple"             # "simple" | "multi_source"
    session_id: Optional[str] = None
    found: bool = True                 # False khi không tìm thấy dữ liệu liên quan
    model: Optional[str] = None        # model LLM đã trả lời
