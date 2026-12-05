"""
Gọi LLM qua API tương thích OpenAI (Gemini hoặc OpenAI).

Thử lần lượt các model trong config.LLM_MODELS: nếu model chính lỗi (quá tải, hết hạn mức,
timeout...) thì chuyển sang model dự phòng. Khi stream, nếu đã gửi được một phần câu trả lời
thì không đổi model nữa (tránh ghép câu trả lời của 2 model).
"""

from __future__ import annotations

import logging
from typing import Iterator, Optional

import config

logger = logging.getLogger("llm")

NO_KEY_ANSWER = (
    "Chưa cấu hình API key cho LLM. Hãy đặt GEMINI_API_KEY (miễn phí tại "
    "https://aistudio.google.com/apikey) hoặc OPENAI_API_KEY trong file .env."
)
FAILED_ANSWER = "Xin lỗi, mô hình AI đang quá tải hoặc gặp lỗi. Vui lòng thử lại sau."

_client = None


def is_configured() -> bool:
    return bool(config.LLM_API_KEY)


def _get_client():
    global _client
    if _client is None:
        from openai import OpenAI
        _client = OpenAI(api_key=config.LLM_API_KEY, base_url=config.LLM_BASE_URL, max_retries=0)
    return _client


def _create(model: str, messages: list[dict], stream: bool):
    return _get_client().chat.completions.create(
        model=model,
        messages=messages,
        max_tokens=config.LLM_MAX_TOKENS,
        temperature=config.LLM_TEMPERATURE,
        timeout=config.LLM_TIMEOUT,
        stream=stream,
    )


def generate(messages: list[dict]) -> tuple[str, Optional[str]]:
    """Sinh cả câu trả lời một lần. Trả về (câu trả lời, tên model đã dùng)."""
    if not is_configured():
        return NO_KEY_ANSWER, None
    for model in config.LLM_MODELS:
        try:
            content = _create(model, messages, stream=False).choices[0].message.content
            if content:
                return content, model
            logger.warning("LLM %s trả về rỗng, thử model tiếp theo", model)
        except Exception as exc:
            logger.error("LLM %s lỗi: %s, thử model tiếp theo", model, exc)
    return FAILED_ANSWER, None


def generate_stream(messages: list[dict], used: Optional[dict] = None) -> Iterator[str]:
    """Sinh câu trả lời từng phần (token). Tên model đã dùng được ghi vào used["model"]."""
    if not is_configured():
        yield NO_KEY_ANSWER
        return
    for model in config.LLM_MODELS:
        emitted = False
        try:
            for part in _create(model, messages, stream=True):
                if part.choices and part.choices[0].delta.content:
                    if not emitted and used is not None:
                        used["model"] = model
                    emitted = True
                    yield part.choices[0].delta.content
            if emitted:
                return
            logger.warning("LLM %s không trả về gì, thử model tiếp theo", model)
        except Exception as exc:
            logger.error("LLM %s lỗi khi stream: %s", model, exc)
            if emitted:
                return
    yield FAILED_ANSWER
