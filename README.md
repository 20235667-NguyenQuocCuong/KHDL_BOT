# Vietnamese News RAG Chatbot

Chatbot hỏi đáp tin tức tiếng Việt sử dụng RAG (Retrieval-Augmented Generation). Hỗ trợ trả lời câu hỏi dựa trên tin tức được thu thập tự động từ 3 nguồn báo: **VnExpress**, **Tuổi Trẻ**, và **Thanh Niên**.

Toàn bộ hệ thống có thể chạy **miễn phí**: embedding chạy local trên máy, LLM dùng Google Gemini (free tier).

---

## Tech Stack

- **Frontend:** React + TailwindCSS (Vite)
- **Backend:** FastAPI (Python 3.11)
  - **Vector DB:** FAISS (cosine similarity)
  - **Embedding:** `intfloat/multilingual-e5-base` (sentence-transformers, chạy local, 768 chiều)
  - **Re-ranker:** Cross-encoder `ms-marco-MiniLM-L-6-v2` (chạy local)
  - **LLM:** Google Gemini qua API tương thích OpenAI (`gemini-3.8-flash`, tự chuyển sang model dự phòng khi quá tải). Có thể dùng OpenAI `gpt-4o-mini` thay thế, fallback Claude Haiku
  - **Crawler:** RSS feeds (tự động mỗi 60 phút)
  - **Scheduler:** APScheduler
- **Deployment:** Docker + docker-compose

### Pipeline

```
RSS feeds → Crawler → Chia chunk → Embedding (local) → FAISS
                                                         │
Câu hỏi → Tiền xử lý → Embedding (local) → Tìm kiếm FAISS → Re-rank → Guard → Gemini → Câu trả lời + nguồn
```

---

## Cấu hình Environment

Tạo file `backend/.env` từ `backend/.env.example`:

```env
# LLM chính – lấy key miễn phí tại https://aistudio.google.com/apikey
GEMINI_API_KEY=...

# Tuỳ chọn
# LLM_MODEL=gemini-3.8-flash
# LLM_BACKUP_MODELS=gemini-flash-latest,gemini-flash-lite-latest
# OPENAI_API_KEY=sk-...        # chỉ dùng cho LLM khi không có GEMINI_API_KEY
# ANTHROPIC_API_KEY=sk-...     # LLM fallback
# EMBEDDING_MODEL=intfloat/multilingual-e5-base
# GUARD_MIN_SIMILARITY=0.83
# CRAWLER_INTERVAL_MINUTES=60
# LOG_LEVEL=INFO
```

> **Lưu ý:** Embedding không cần API key. Lần chạy đầu tiên sẽ tự tải model (~1GB) từ HuggingFace.
> Nếu đổi `EMBEDDING_MODEL`, cần xoá thư mục `backend/faiss_data/` và crawl lại vì số chiều vector thay đổi.

---

## Development (Local)

Yêu cầu: **Python 3.11** (một số thư viện chưa hỗ trợ 3.14), **Node.js 18+**.

### 1. Backend

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # Windows  (Linux/macOS: source venv/bin/activate)
pip install -r requirements.txt
# Nếu venv được tạo bằng uv (không có pip bên trong): uv pip install -r requirements.txt
```

### 2. Crawl dữ liệu lần đầu

```bash
python crawl_and_index.py
```

Lần đầu mất vài phút (tải model + embed ~2400 chunk trên CPU). Các lần sau chỉ embed bài mới.

### 3. Chạy server

```bash
# Backend (http://localhost:8000, docs: /docs)
uvicorn main:app --reload --port 8000

# Frontend (terminal khác, http://localhost:5173)
cd frontend
npm install
npm run dev
```

Backend tự crawl khi khởi động và lặp lại mỗi `CRAWLER_INTERVAL_MINUTES` phút.

---

## Docker

```bash
docker-compose up --build

# Frontend:    http://localhost:5173
# Backend API: http://localhost:8000
# API Docs:    http://localhost:8000/docs
```

Model HuggingFace được cache trong volume `huggingface_cache`, FAISS index trong volume `faiss_data`.

---

## API Endpoints

| Method | Endpoint | Mô tả |
| :--- | :--- | :--- |
| `POST` | `/chat` | Gửi câu hỏi, nhận câu trả lời và nguồn trích dẫn (`?stream=true` để stream từng token) |
| `GET` | `/stats` | Thống kê số bài báo/chunk trong database |
| `GET` | `/health` | Health check |

---

## Nguồn dữ liệu

| Chủ đề | VnExpress | Tuổi Trẻ | Thanh Niên |
| :--- | :---: | :---: | :---: |
| Công nghệ | ✓ | ✓ | ✓ |
| Kinh tế | ✓ | ✓ | ✓ |
| Thể thao | ✓ | ✓ | ✓ |
| Thế giới | ✓ | ✓ | ✓ |

---

## Xử lý sự cố

| Vấn đề | Cách xử lý |
| :--- | :--- |
| `faiss-cpu==1.9.0` không cài được | Đang dùng Python 3.14 – chuyển sang venv Python 3.11 |
| Gemini báo `503 high demand` / timeout | Tạm thời; hệ thống tự thử model dự phòng. Có thể đặt `LLM_MODEL=gemini-flash-lite-latest` |
| Gemini báo `404 model no longer available` | Đổi `LLM_MODEL` sang model còn hỗ trợ (xem danh sách tại AI Studio) |
| Câu hỏi ngoài phạm vi vẫn được trả lời / câu đúng bị chặn | Chỉnh `GUARD_MIN_SIMILARITY` (mặc định 0.83 cho e5-base) |
| Crawler báo `429 Too Many Requests` | Báo chặn tạm do crawl liên tục, đợi một lúc rồi chạy lại |
