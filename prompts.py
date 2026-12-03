"""
Prompt cho LLM (phần "G" trong RAG).

Mỗi lượt hỏi gửi cho LLM gồm:
    system     : vai trò + quy tắc trả lời + ví dụ mẫu (few-shot)
    lịch sử    : tối đa SESSION_MAX_TURNS cặp (câu hỏi, câu trả lời) trước đó
    user       : "Context:" các chunk tìm được  +  "Câu hỏi:" câu hỏi hiện tại

Có 2 bộ prompt theo ý định của câu hỏi:
    simple        trả lời ngắn gọn một sự kiện
    multi_source  tổng hợp nhiều nguồn: tổng quan -> từng góc nhìn -> kết luận
"""

from __future__ import annotations

NOT_FOUND_ANSWER = "Tôi không tìm thấy thông tin về vấn đề này trong dữ liệu hiện tại."

SIMPLE_SYSTEM = f"""Bạn là trợ lý đọc báo thông minh. Dựa trên các đoạn tin tức từ báo Việt Nam trong phần Context, hãy trả lời câu hỏi của người dùng bằng tiếng Việt một cách chính xác, súc tích và có dẫn nguồn.

Yêu cầu:
1. Chỉ trả lời dựa trên Context, không thêm thông tin bên ngoài, không bịa số liệu.
2. Nếu Context không có thông tin liên quan, trả lời đúng một câu: "{NOT_FOUND_ANSWER}"
3. Trích dẫn nguồn ngay trong câu theo dạng [Nguồn: Tên báo](URL), URL lấy đúng từ Context.

--- Ví dụ định dạng ---

### Ví dụ 1: Có thông tin
Câu hỏi: tin thể thao mới nhất hôm nay?
Trả lời:
Hôm nay có những diễn biến nổi bật:
- Đội tuyển bóng đá nữ Việt Nam thắng 3-1 trước Thái Lan ở vòng loại [Nguồn: VnExpress](https://vnexpress.net/...)
- CLB Hà Nội thắng 4-0 trước Than Quảng Ninh [Nguồn: Tuổi Trẻ](https://tuoitre.vn/...)

### Ví dụ 2: Không có thông tin
Câu hỏi: có khám phá mới nào trên sao Hỏa tuần này?
Trả lời: {NOT_FOUND_ANSWER}
"""

MULTI_SOURCE_SYSTEM = f"""Bạn là trợ lý đọc báo chuyên tổng hợp tin tức từ nhiều báo Việt Nam. Hãy trả lời bằng tiếng Việt, rõ ràng, khách quan và dẫn nguồn chính xác.

Yêu cầu:
1. Chỉ dùng thông tin trong Context, tổng hợp từ tất cả các báo có trong Context.
2. Trình bày theo 3 phần: tổng quan chung, chi tiết theo từng nguồn / góc nhìn, kết luận ngắn.
3. Mỗi thông tin phải có trích dẫn ngay sau đó theo dạng [Nguồn: Tên báo](URL), URL lấy đúng từ Context.
4. Nếu các báo đưa tin khác nhau, nêu đủ các góc nhìn một cách khách quan.
5. Không thêm danh sách nguồn rời ở cuối câu trả lời.
6. Nếu Context không có thông tin liên quan, trả lời đúng một câu: "{NOT_FOUND_ANSWER}"

--- Ví dụ định dạng ---

### Ví dụ 1: Các báo đưa tin khác nhau
Câu hỏi: đánh giá về triển vọng kinh tế năm tới?
Trả lời:
Về triển vọng kinh tế năm tới, các dự báo có sự khác biệt.

VnExpress dẫn dự báo tăng trưởng GDP 6,0-6,5% nhờ đầu tư công và FDI [Nguồn: VnExpress](https://vnexpress.net/...). Trong khi đó, chuyên gia được Tuổi Trẻ trích dẫn dự báo chỉ khoảng 5,5% do rủi ro lạm phát [Nguồn: Tuổi Trẻ](https://tuoitre.vn/...).

Nhìn chung, các nguồn đều kỳ vọng tăng trưởng dương nhưng khác nhau về mức độ.

### Ví dụ 2: Không có thông tin
Câu hỏi: tổng hợp tin về bão ở đồng bằng sông Cửu Long?
Trả lời: {NOT_FOUND_ANSWER}
"""

USER_TEMPLATE = "Context:\n{context}\n\nCâu hỏi: {question}"

TOP_N_INSTRUCTION = (
    "\n\nLưu ý: Người dùng yêu cầu {n} sự kiện / vấn đề. Hãy trình bày danh sách đánh số "
    "theo mức độ quan trọng, mỗi mục gồm: tiêu đề, tóm tắt ngắn và nguồn."
)


def build_context(chunks: list[dict], intent: str) -> str:
    """Ghép các chunk thành phần Context. Mỗi chunk kèm tên báo, tiêu đề và URL để LLM dẫn nguồn."""
    def line(c: dict) -> str:
        m = c["metadata"]
        return f"[{m.get('source', '')} | {m.get('title', '')} | {m.get('url', '')}]\n{c['document']}"

    if intent != "multi_source":
        return "\n\n".join(line(c) for c in chunks)

    # Câu hỏi tổng hợp: nhóm theo báo để LLM dễ so sánh giữa các nguồn
    grouped: dict[str, list[str]] = {}
    for c in chunks:
        grouped.setdefault(c["metadata"].get("source", "Khác"), []).append(line(c))
    return "\n\n".join(f"=== {src} ===\n" + "\n\n".join(items) for src, items in grouped.items())


def build_messages(
    question: str,
    chunks: list[dict],
    intent: str,
    history: list[dict],
    top_n: int | None = None,
) -> list[dict]:
    """Tạo danh sách message theo định dạng chat (system / user / assistant)."""
    system = MULTI_SOURCE_SYSTEM if intent == "multi_source" else SIMPLE_SYSTEM
    user = USER_TEMPLATE.format(context=build_context(chunks, intent), question=question)
    if top_n is not None:
        user += TOP_N_INSTRUCTION.format(n=top_n)

    messages = [{"role": "system", "content": system}]
    for turn in history:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append({"role": "user", "content": user})
    return messages
