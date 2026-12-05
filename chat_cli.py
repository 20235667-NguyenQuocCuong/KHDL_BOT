#!/usr/bin/env python3
"""
Chat với bot ngay trong terminal (cần có index và GEMINI_API_KEY trong .env).

    python chat_cli.py                       # hỏi liên tục, giữ lịch sử hội thoại
    python chat_cli.py "giá vàng hôm nay"    # hỏi một câu rồi thoát
    python chat_cli.py --source VnExpress    # chỉ tìm trong VnExpress

Trong chế độ hỏi liên tục: gõ /moi để bắt đầu hội thoại mới, /thoat để thoát.
"""

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
sys.path.insert(0, str(Path(__file__).parent))

import config


def ask(question: str, session_id, filters) -> str:
    from chatbot import chat_stream
    from models import ChatRequest

    req = ChatRequest(question=question, session_id=session_id, filters=filters)
    print("Bot: ", end="", flush=True)
    done = {}
    for event in chat_stream(req):
        data = json.loads(event[len("data: "):])
        if "token" in data:
            print(data["token"], end="", flush=True)
        else:
            done = data["done"]
    print(f"\n\n[intent={done.get('intent')} | model={done.get('model')} | found={done.get('found')}]")
    for s in done.get("sources", []):
        print(f"  - {s['source']}: {s['title']}  {s['url']}")
    print()
    return done.get("session_id")


def main() -> int:
    parser = argparse.ArgumentParser(description="Chat với bot tin tức trong terminal")
    parser.add_argument("question", nargs="?", help="Câu hỏi (bỏ trống để hỏi liên tục)")
    parser.add_argument("--source", action="append", default=[], help="Lọc theo báo")
    parser.add_argument("--category", action="append", default=[], help="Lọc theo chuyên mục")
    args = parser.parse_args()

    config.setup_logging()
    import faiss_embedder as fe
    import llm
    from models import ChatFilters

    fe.init_index()
    if not fe._documents:
        print(f"Index trống tại {config.FAISS_PATH}. Hãy chạy crawl_and_embed.py trước.")
        return 1
    if not llm.is_configured():
        print("Chưa có GEMINI_API_KEY hoặc OPENAI_API_KEY trong .env.")
        return 1

    filters = ChatFilters(sources=args.source, categories=args.category)
    if args.question:
        ask(args.question, None, filters)
        return 0

    print(f"Chatbot tin tức ({len(fe._documents)} chunk, model {config.LLM_MODEL}). /moi: hội thoại mới, /thoat: thoát\n")
    session_id = None
    while True:
        try:
            q = input("Bạn: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not q:
            continue
        if q == "/thoat":
            return 0
        if q == "/moi":
            session_id = None
            print("(Đã bắt đầu hội thoại mới)\n")
            continue
        session_id = ask(q, session_id, filters)


if __name__ == "__main__":
    sys.exit(main())
