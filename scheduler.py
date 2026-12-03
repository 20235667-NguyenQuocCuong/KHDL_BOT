"""
Crawl định kỳ bằng APScheduler.

Bộ lập lịch chạy trong một luồng nền của chính tiến trình server, nên:
    - không cần dịch vụ ngoài, không tốn phí (crawl RSS + embedding đều chạy trên máy);
    - chỉ hoạt động khi server đang bật.
Mỗi lượt: crawl RSS -> bỏ bài đã có trong index -> embed bài mới -> lưu FAISS.
Hai lượt không bao giờ chạy chồng lên nhau (max_instances=1 + khoá _run_lock).
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from typing import Optional

import config
import crawler
import faiss_embedder as fe

logger = logging.getLogger("scheduler")

_scheduler = None
_run_lock = threading.Lock()
_status: dict = {
    "running": False,
    "runs": 0,
    "last_started_at": None,
    "last_finished_at": None,
    "last_new_articles": None,
    "last_new_chunks": None,
    "last_duration_seconds": None,
    "last_error": None,
}

JOB_ID = "periodic_crawl"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_once(limit: Optional[int] = None) -> dict:
    """Chạy một lượt crawl + embed. Nếu đang có lượt khác chạy thì bỏ qua."""
    if not _run_lock.acquire(blocking=False):
        logger.info("Đang có lượt crawl khác chạy, bỏ qua")
        return {"skipped": True, **status()}
    try:
        _status.update(running=True, last_started_at=_now(), last_error=None)
        t0 = time.time()
        config.MAX_ARTICLES_PER_FEED = limit or 0
        articles = crawler.run_crawl()
        fe.init_index()
        n_chunks = fe.embed_articles(articles) if articles else 0
        _status.update(
            runs=_status["runs"] + 1,
            last_new_articles=len(articles),
            last_new_chunks=n_chunks,
            last_duration_seconds=round(time.time() - t0, 1),
        )
        logger.info("Crawl định kỳ xong: %d bài mới, %d chunk mới", len(articles), n_chunks)
    except Exception as exc:
        logger.error("Crawl định kỳ lỗi: %s", exc, exc_info=True)
        _status["last_error"] = str(exc)
    finally:
        _status.update(running=False, last_finished_at=_now())
        _run_lock.release()
    return {"skipped": False, **status()}


def run_in_background(limit: Optional[int] = None) -> bool:
    """Chạy một lượt ở luồng nền. Trả False nếu đang có lượt khác chạy."""
    if _run_lock.locked():
        return False
    threading.Thread(target=run_once, kwargs={"limit": limit}, daemon=True).start()
    return True


def start() -> None:
    global _scheduler
    if not config.CRAWLER_ENABLED or _scheduler is not None:
        return
    from apscheduler.schedulers.background import BackgroundScheduler

    # Mặc định lượt đầu chạy sau 1 chu kỳ; CRAWL_ON_STARTUP=true thì chạy ngay khi bật server
    extra = {"next_run_time": datetime.now(timezone.utc)} if config.CRAWL_ON_STARTUP else {}
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        run_once,
        "interval",
        minutes=config.CRAWLER_INTERVAL_MINUTES,
        id=JOB_ID,
        max_instances=1,
        coalesce=True,  # máy ngủ lỡ nhiều lượt thì chỉ chạy bù 1 lượt
        **extra,
    )
    _scheduler.start()
    logger.info("Đã bật crawl định kỳ: mỗi %d phút", config.CRAWLER_INTERVAL_MINUTES)


def shutdown() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None


def status() -> dict:
    job = _scheduler.get_job(JOB_ID) if _scheduler else None
    return {
        "enabled": _scheduler is not None,
        "interval_minutes": config.CRAWLER_INTERVAL_MINUTES,
        "next_run_at": job.next_run_time.isoformat(timespec="seconds") if job and job.next_run_time else None,
        **_status,
    }
