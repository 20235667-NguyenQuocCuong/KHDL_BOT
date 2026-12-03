# KHDL_BOT – Chatbot hỏi đáp tin tức tiếng Việt (RAG)

Hệ thống chatbot hỏi đáp tin tức tiếng Việt theo hướng RAG (Retrieval-Augmented Generation), làm theo từng giai đoạn:

| Giai đoạn | Nội dung | Trạng thái |
|---|---|---|
| 1 | Thu thập dữ liệu (crawler) + tạo vector (embedding) + lưu FAISS | Xong (báo cáo giữa kỳ) |
| 2 | Xử lý câu hỏi + tìm kiếm ngữ nghĩa (retrieval) + rerank bằng cross-encoder | Xong |
| 3 | Sinh câu trả lời bằng LLM, lịch sử hội thoại, API `/chat`, crawl định kỳ | Chưa làm |
| 4 | Giao diện web, Docker | Chưa làm |

## 1. Pipeline

### 1.1. Giai đoạn 1: Crawler + Embedding

```
RSS feed (12 feed: VnExpress, Tuổi Trẻ, Thanh Niên × 4 chuyên mục)
   │  feedparser
   ▼
Lấy link bài ──► requests + BeautifulSoup (CSS selector riêng cho từng báo)
   │               └─ nếu không trích được nội dung thì dùng summary trong RSS
   ▼
Article (title, content, url, source, category, published_at, crawled_at)
   │  bỏ URL trùng (trong phiên crawl và so với index đã có)
   ▼
Chunking: ~230 từ/chunk, chồng lấn ~38 từ (CHUNK_SIZE=300, CHUNK_OVERLAP=50 token)
   │
   ▼
Embedding: intfloat/multilingual-e5-base (768 chiều, chạy local, tiền tố "passage: ")
   │  chuẩn hoá L2
   ▼
FAISS IndexFlatIP (inner product trên vector đơn vị = cosine)
   └─► faiss_data/index.faiss + faiss_data/metadata.pkl
```

### 1.2. Giai đoạn 2: Tìm kiếm ngữ nghĩa + Rerank

```
Câu hỏi người dùng
   │  query_processing.py
   ├─ Chuẩn hoá: bỏ khoảng trắng thừa, chữ thường, Unicode NFKC
   ├─ Mở rộng truy vấn: thêm biến thể có dấu / không dấu của từ khoá ("tong hop" -> "tổng hợp")
   └─ Nhận diện ý định: simple | multi_source (tổng hợp, so sánh, "top N"...)
   ▼
Embedding câu hỏi (cùng model e5, tiền tố "query: "), chuẩn hoá L2
   ▼  retriever.py
FAISS: lấy 30 (simple) / 50 (multi_source) chunk có cosine cao nhất
   │   (có lọc theo báo / chuyên mục thì tính cosine trên tập chunk đã lọc)
   ▼  search.py
Guard: cosine cao nhất < 0.80  => coi như không có dữ liệu, dừng
   ▼  reranker.py
Cross-encoder chấm lại từng cặp (câu hỏi, chunk), chuẩn hoá min-max về [0, 1]
   │   giữ 8 (simple) / 20 (multi_source) / N (câu hỏi "top N") chunk
   ▼
Danh sách chunk + danh sách bài nguồn (bỏ trùng URL)  ──►  đầu vào cho LLM ở giai đoạn 3
```

**Vì sao cần 2 bước (retrieve rồi rerank)?**

- **Bi-encoder** (model embedding) mã hoá câu hỏi và chunk riêng rẽ, nên vector chunk tính sẵn một lần và tìm trên FAISS rất nhanh, nhưng độ chính xác hạn chế.
- **Cross-encoder** đọc câu hỏi và chunk cùng lúc nên chấm điểm chính xác hơn, nhưng phải chạy model cho từng cặp. Vì vậy chỉ dùng để sắp xếp lại vài chục ứng viên.

Điểm cosine giữa câu hỏi $q$ và chunk $d$ (đều đã chuẩn hoá nên $\|q\| = \|d\| = 1$):

$$\cos(q, d) = \frac{q \cdot d}{\|q\|\,\|d\|} = q \cdot d$$

## 2. Cấu trúc thư mục

| File | Nội dung |
|---|---|
| `config.py` | Danh sách RSS feed, model embedding, kích thước chunk, đường dẫn lưu |
| `models.py` | Lớp `Article` (pydantic) |
| `crawler.py` | Đọc RSS, tải bài, trích nội dung theo từng báo, bỏ URL trùng |
| `faiss_embedder.py` | Chunking, embedding, lưu và nạp FAISS, bỏ bài đã có trong index, thống kê |
| `crawl_and_embed.py` | Chạy toàn bộ pipeline từ dòng lệnh |
| `inspect_index.py` | In thống kê index và vài chunk/vector mẫu |
| `query_processing.py` | Chuẩn hoá, mở rộng câu hỏi, nhận diện ý định, tách "top N" |
| `multi_source_keywords.txt` | Từ khoá nhận diện câu hỏi tổng hợp (mỗi dòng một từ) |
| `retriever.py` | Embed câu hỏi, tìm top-k chunk trên FAISS, lọc theo báo / chuyên mục |
| `reranker.py` | Cross-encoder chấm điểm lại các chunk ứng viên |
| `search.py` | Ghép các bước thành pipeline tìm kiếm `search()` |
| `search_cli.py` | Thử tìm kiếm từ dòng lệnh |
| `server.py` | API FastAPI để kiểm thử bằng Postman |
| `postman_collection.json` | Bộ request Postman dựng sẵn |

## 3. Cài đặt

Yêu cầu Python 3.10 trở lên.

```bash
git clone https://github.com/20235667-NguyenQuocCuong/KHDL_BOT.git
cd KHDL_BOT

python -m venv venv
# Windows
venv\Scripts\activate
# Linux / macOS
source venv/bin/activate

pip install -r requirements.txt
```

- Không cần API key.
- Lần chạy đầu sẽ tự tải model embedding (khoảng 1 GB) từ HuggingFace. Lần đầu dùng rerank sẽ tải thêm model cross-encoder (khoảng 90 MB).
- Trên Windows, nếu terminal bị lỗi font tiếng Việt thì chạy `set PYTHONIOENCODING=utf-8` (cmd) hoặc `$env:PYTHONIOENCODING="utf-8"` (PowerShell).

## 4. Chạy bằng dòng lệnh

```bash
# Demo nhanh: mỗi feed lấy 2 bài, xoá index cũ trước khi chạy
python crawl_and_embed.py --limit 2 --reset

# Crawl đầy đủ (chạy lại thì chỉ thêm bài mới)
python crawl_and_embed.py

# Xem kết quả: thống kê và 5 chunk mẫu
python inspect_index.py --n 5
```

| Tham số | Ý nghĩa |
|---|---|
| `--limit N` | Mỗi feed chỉ lấy tối đa N bài |
| `--reset` | Xoá `faiss_data/` trước khi chạy |
| `--n N` (inspect) | Số chunk mẫu in ra |

### Tìm kiếm (giai đoạn 2)

```bash
python search_cli.py "kinh tế Việt Nam"
python search_cli.py "tổng hợp tin thể thao" --source "Tuoi Tre"
python search_cli.py "trí tuệ nhân tạo" --no-rerank --k 5
python search_cli.py "kinh tế Việt Nam" --k 5 --compare     # so sánh trước / sau rerank
```

| Tham số | Ý nghĩa |
|---|---|
| `--source` | Lọc theo báo: `VnExpress`, `Tuoi Tre`, `Thanh Nien` (lặp lại được) |
| `--category` | Lọc theo chuyên mục: `Cong nghe`, `Kinh te`, `The thao`, `The gioi` |
| `--k N` | Số chunk kết quả (mặc định 8, hoặc 20 với câu hỏi tổng hợp) |
| `--no-rerank` | Chỉ dùng FAISS |
| `--compare` | In kết quả chỉ FAISS và FAISS + rerank cạnh nhau |

## 5. Kiểm thử bằng Postman

### 5.1. Khởi động server

```bash
uvicorn server:app --reload --port 8000
```

Có thể kiểm tra nhanh trên trình duyệt:
- `http://127.0.0.1:8000/health`
- `http://127.0.0.1:8000/docs`: Swagger UI, gọi thử API ngay trên trình duyệt

### 5.2. Import collection

1. Mở Postman, chọn **Import**, rồi chọn file `postman_collection.json`.
2. Collection **KHDL_BOT - Crawler, Embedding & Retrieval** sẽ xuất hiện, có sẵn biến `base_url = http://127.0.0.1:8000`. Đổi cổng thì sửa biến này ở tab *Variables* của collection.

### 5.3. Danh sách endpoint

| # | Method | Endpoint | Tham số | Mô tả |
|---|---|---|---|---|
| 1 | GET | `/health` | | Kiểm tra server |
| 2 | GET | `/feeds` | | Danh sách 12 RSS feed |
| 3 | POST | `/crawl` | `limit`, `clear_visited` | Chỉ crawl, giữ bài trong bộ nhớ |
| 4 | GET | `/articles` | `full` | Xem bài đã crawl nhưng chưa embed |
| 5 | POST | `/embed` | | Embed các bài đang chờ vào FAISS |
| 6 | POST | `/crawl-and-embed` | `limit`, `reset` | Chạy cả pipeline |
| 7 | GET | `/stats` | | Thống kê index theo nguồn và chuyên mục |
| 8 | GET | `/chunks` | `skip`, `limit`, `source`, `vector_preview` | Xem chunk đã lưu, kèm vector rút gọn và độ dài vector |
| 9 | POST | `/chunk-preview` | body JSON | Thử chia chunk một đoạn văn bản |
| 10 | DELETE | `/index` | | Xoá toàn bộ index |
| 11 | POST | `/query/analyze` | body JSON | Chuẩn hoá, mở rộng câu hỏi, nhận diện ý định |
| 12 | POST | `/retrieve` | body JSON | Chỉ tìm bằng FAISS (cosine) |
| 13 | POST | `/search` | body JSON | Pipeline đầy đủ: phân tích, FAISS, guard, rerank |
| 14 | POST | `/search/compare` | body JSON | Thứ hạng trước và sau rerank |

Body của các endpoint 12-14:

```jsonc
{
  "question": "kinh tế Việt Nam",
  "sources": [],          // lọc theo báo, rỗng = tất cả
  "categories": [],       // lọc theo chuyên mục
  "top_k": null,          // null = theo ý định (8 hoặc 20)
  "rerank": null,         // null = theo RERANKER_ENABLED
  "guard": null,          // null = theo GUARD_ENABLED
  "include_text": true    // có trả về nội dung chunk không
}
```

### 5.4. Kịch bản kiểm thử gợi ý

Chạy lần lượt theo thứ tự sau.

**Bước 1. `DELETE /index`**: bắt đầu từ index trống.
```json
{ "status": "cleared" }
```

**Bước 2. `POST /crawl?limit=2`**: crawl 2 bài mỗi feed. Kết quả mong đợi: `crawled` khoảng 24 bài, mỗi bài có `content_length > 0`.
```json
{
  "crawled": 24,
  "pending_total": 24,
  "elapsed_seconds": 12.8,
  "articles": [
    {
      "title": "Nữ kỹ sư đứng sau mô hình AI làm phim gây sốt ở Trung Quốc",
      "source": "VnExpress",
      "category": "Cong nghe",
      "content_length": 9305,
      "content_preview": "..."
    }
  ]
}
```

**Bước 3. `GET /articles`**: thấy 24 bài đang chờ embed.

**Bước 4. `POST /embed`**: embed các bài đó. Lần đầu sẽ lâu hơn vì phải nạp model.
```json
{
  "articles_input": 24,
  "new_chunks": 98,
  "elapsed_seconds": 27.2,
  "stats": { "total_chunks": 98, "sources_breakdown": { "VnExpress": 42, "Tuoi Tre": 32, "Thanh Nien": 24 } }
}
```

**Bước 5. `GET /stats`**: kiểm tra `vector_dim = 768`, `total_articles = 24`, `pending_articles = 0`.

**Bước 6. `GET /chunks?limit=2&vector_preview=6`**: mỗi chunk có metadata, văn bản, `word_count` không vượt quá 230 và `vector_norm` xấp xỉ 1.0 (đã chuẩn hoá).

**Bước 7. Kiểm tra chống trùng**: gọi `POST /crawl?limit=2&clear_visited=true` rồi `POST /embed`. Các bài đã có trong index bị bỏ qua, nên `new_chunks` chỉ tính cho bài mới (có thể bằng 0).

**Bước 8. `POST /chunk-preview`** với body:
```json
{
  "text": "Đội tuyển Việt Nam giành chiến thắng 2-0 trước Thái Lan trong trận chung kết lượt đi. Hai bàn thắng được ghi ở hiệp hai.",
  "chunk_size": 13,
  "overlap": 4
}
```
Văn bản 25 từ được chia thành 4 chunk (10, 10, 10 và 4 từ), hai chunk liền kề trùng nhau 3 từ. Số từ mỗi chunk tính bằng `int(chunk_size / 1.3)`, số từ chồng lấn tính bằng `int(overlap / 1.3)`.

**Bước 9. `POST /embed` khi không còn bài chờ**: trả lỗi `400`.
```json
{ "detail": "Chưa có bài nào. Gọi POST /crawl trước." }
```

**Bước 10. `POST /crawl-and-embed?limit=1&reset=true`**: chạy lại cả pipeline trong một request.

### 5.5. Kịch bản kiểm thử giai đoạn 2

Cần có index trước (ví dụ `POST /crawl-and-embed?limit=2`).

**Bước 11. `POST /query/analyze`** với `{"question": "Tong hop tin THE THAO tuần qua"}`:
```json
{
  "original": "Tong hop tin THE THAO tuần qua",
  "normalized": "tong hop tin the thao tuần qua",
  "expanded": "tong hop tin the thao tuần qua tuan qua tổng hợp",
  "intent": "multi_source",
  "top_n": null
}
```

**Bước 12. `POST /retrieve`** với `{"question": "bóng đá", "top_k": 3}`: 3 chunk có `similarity` giảm dần.

**Bước 13. `POST /search`** với `{"question": "kinh tế Việt Nam"}`: `intent = simple`, `retrieval_top_k = 30`, `final_top_k = 8`, `guarded = false`. Mỗi chunk có `similarity` (cosine) và `rerank_score`; danh sách `sources` không trùng URL.

**Bước 13b. Lọc nguồn** với `{"question": "tổng hợp tin thể thao", "sources": ["Tuoi Tre"]}`: mọi chunk đều thuộc Tuổi Trẻ; câu hỏi có "tổng hợp" nên `intent = multi_source`, `final_top_k = 20`.

**Bước 13c. Câu hỏi ngoài dữ liệu** với `{"question": "công thức nấu phở bò"}`: `top_similarity` khoảng 0.77, `guarded = true`, `found = false`, `chunks` rỗng.

**Bước 13d. Top N** với `{"question": "top 3 tin thế giới"}`: `top_n = 3`, trả về đúng 3 chunk.

**Bước 14. `POST /search/compare`** với `{"question": "kinh tế Việt Nam", "top_k": 5}`: `faiss_rerank[i].rank_before` cho biết chunk đó đứng thứ mấy theo cosine trước khi rerank.

**Bước 15. Lỗi**: `question` rỗng trả `400`; gọi khi index trống trả `400`.

## 6. Kết quả chạy thử

### Giai đoạn 1

Chạy với `--limit 2` trên CPU:

| Chỉ số | Giá trị |
|---|---|
| Số bài crawl | 24 bài / 12 feed |
| Thời gian crawl | khoảng 13 giây |
| Số chunk | 98 (trung bình 4,1 chunk/bài) |
| Số từ / chunk | trung bình 210 (min 57, max 230) |
| Thời gian embedding | khoảng 27 giây |
| Số chiều vector | 768, đã chuẩn hoá (‖v‖ = 1) |
| Theo nguồn | VnExpress 42, Tuổi Trẻ 32, Thanh Niên 24 chunk |

### Giai đoạn 2

Chạy trên CPU với index 49 chunk:

| Chỉ số | Giá trị |
|---|---|
| Thời gian embed câu hỏi + tìm FAISS | dưới 0,1 giây (sau khi đã nạp model) |
| Thời gian rerank 30 ứng viên | khoảng 0,5–4 giây (lần đầu lâu hơn vì nạp model) |
| Cosine cao nhất, câu hỏi đúng chủ đề | 0,81–0,85 (8 câu thử) |
| Cosine cao nhất, câu hỏi ngoài chủ đề | 0,77–0,79 (6 câu thử: nấu ăn, thời tiết, âm nhạc...) |
| Ngưỡng guard chọn | 0,80 |

## 7. Cấu hình qua biến môi trường

Có thể đặt các biến sau trong file `.env`:

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `FAISS_PATH` | `./faiss_data` | Thư mục lưu index |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-base` | Model embedding |
| `EMBEDDING_PASSAGE_PREFIX` | `passage: ` | Tiền tố cho văn bản (để rỗng khi dùng `BAAI/bge-m3`) |
| `EMBEDDING_BATCH_SIZE` | `32` | Batch size khi encode |
| `MAX_ARTICLES_PER_FEED` | `0` | Giới hạn số bài mỗi feed, 0 là không giới hạn |
| `LOG_LEVEL` | `INFO` | Mức log |
| `QUERY_NORMALIZE_DIACRITICS` | `false` | Đổi "đ" thành "d" khi chuẩn hoá câu hỏi |
| `RERANKER_ENABLED` | `true` | Bật / tắt rerank |
| `RERANKER_MODEL` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Model cross-encoder |
| `RERANKER_THRESHOLD` | `0.1` | Bỏ chunk có điểm rerank (đã chuẩn hoá) thấp hơn |
| `GUARD_ENABLED` | `true` | Bật / tắt chặn câu hỏi ngoài dữ liệu |
| `GUARD_MIN_SIMILARITY` | `0.80` | Ngưỡng cosine tối thiểu của chunk tốt nhất |

> Đổi `EMBEDDING_MODEL` thì số chiều vector cũng đổi. Khi đó cần xoá `faiss_data/` (hoặc dùng `--reset`) rồi crawl lại.
