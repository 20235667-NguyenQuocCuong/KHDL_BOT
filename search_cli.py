#!/usr/bin/env python3
"""
Thử tìm kiếm ngữ nghĩa từ dòng lệnh (cần chạy crawl_and_embed.py trước).

    python search_cli.py "giá vàng hôm nay"
    python search_cli.py "tổng hợp tin bóng đá tuần qua" --source VnExpress
    python search_cli.py "lãi suất ngân hàng" --no-rerank --k 5
    python search_cli.py "AI tạo video" --compare      # so sánh trước / sau rerank
"""

import argparse
import os
import sys
from pathlib import Path

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
sys.path.insert(0, str(Path(__file__).parent))

import config


def _print_chunks(title: str, chunks: list[dict], width: int = 110) -> None:
    print(f"\n--- {title} ({len(chunks)} chunk) ---")
    for rank, c in enumerate(chunks, 1):
        m = c["metadata"]
        score = f"cos={c['similarity']:.4f}"
        if "rerank_score" in c:
            score += f" | rerank={c['rerank_score']:.4f} (raw {c['rerank_score_raw']:+.2f})"
        print(f"{rank:>2}. [{m['source']} / {m['category']}] {m['title']}")
        print(f"    {score} | chunk #{m.get('chunk_index', 0)} | id={c['id']}")
        print(f"    {c['document'][:width]}...")


def main() -> int:
    parser = argparse.ArgumentParser(description="Tìm kiếm ngữ nghĩa trên FAISS index")
    parser.add_argument("question", help="Câu hỏi")
    parser.add_argument("--source", action="append", help="Lọc theo báo (lặp lại được)")
    parser.add_argument("--category", action="append", help="Lọc theo chuyên mục (lặp lại được)")
    parser.add_argument("--k", type=int, default=None, help="Số chunk kết quả")
    parser.add_argument("--no-rerank", action="store_true", help="Tắt cross-encoder")
    parser.add_argument("--compare", action="store_true", help="In kết quả trước và sau rerank")
    args = parser.parse_args()

    config.setup_logging()
    import faiss_embedder as fe
    from search import search

    fe.init_index()
    if not fe._documents:
        print(f"Index trống tại {config.FAISS_PATH}. Hãy chạy crawl_and_embed.py trước.")
        return 1

    if args.compare:
        base = search(args.question, args.source, args.category, use_reranker=False, top_k=args.k, use_guard=False)
        rr = search(args.question, args.source, args.category, use_reranker=True, top_k=args.k, use_guard=False)
        print("Phân tích câu hỏi:", base["query"])
        _print_chunks("Chỉ FAISS (cosine)", base["chunks"])
        _print_chunks("FAISS + rerank", rr["chunks"])
        return 0

    res = search(args.question, args.source, args.category, use_reranker=not args.no_rerank, top_k=args.k)
    print("Phân tích câu hỏi:", res["query"])
    print("Tham số:", res["params"])
    print(f"Ứng viên: {res['num_candidates']} | cosine cao nhất: {res['top_similarity']} "
          f"| guard: {res['guarded']} | retrieve {res['retrieve_seconds']}s, rerank {res['rerank_seconds']}s")
    if not res["found"]:
        print("\nKhông tìm thấy dữ liệu liên quan.")
        return 0
    _print_chunks("Kết quả", res["chunks"])
    print("\nNguồn:")
    for s in res["sources"]:
        print(f" - {s['source']}: {s['title']} ({s['url']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
