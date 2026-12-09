"""In-memory background jobs (single-instance) + the scheduled-post publisher loop."""
import asyncio
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select

from config import settings
from database import SessionLocal
from models import ContentQueue
from schemas import ScanJob

log = logging.getLogger(__name__)

SCAN_JOBS: dict[str, ScanJob] = {}
_tasks: set[asyncio.Task] = set()


def spawn(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


def new_scan_job() -> ScanJob:
    job = ScanJob(job_id=uuid.uuid4().hex[:10], status="queued", started_at=datetime.now(timezone.utc))
    SCAN_JOBS[job.job_id] = job
    return job


async def run_scan(job: ScanJob, niche_tag: str, platform: str, audit_top: int) -> None:
    from services.auditor import audit_viral_post
    from services.discovery import fetch_viral_niche

    job.status = "running"
    try:
        job.message = f"Scraping #{niche_tag.lstrip('#')} on {platform}…"
        ids = await fetch_viral_niche(niche_tag, platform)
        job.benchmark_ids = ids
        if not ids:
            job.message = "No posts found (check APIFY_API_TOKEN and the hashtag)."
        for n, bid in enumerate(ids[:audit_top], 1):
            job.message = f"Auditing outlier {n}/{min(audit_top, len(ids))}…"
            try:
                await audit_viral_post(bid)
                job.audited_ids.append(bid)
            except Exception as e:
                log.exception("audit %s failed", bid)
                job.message = f"Audit {bid} failed: {e}"
        job.status = "done"
        job.message = f"Found {len(ids)} outliers, audited {len(job.audited_ids)}."
    except Exception as e:
        log.exception("scan failed")
        job.status = "error"
        job.message = str(e)
    finally:
        job.finished_at = datetime.now(timezone.utc)


async def scheduler_loop(interval: int = 60) -> None:
    """Publish queue items whose scheduled_at has passed. Note: free Render instances sleep when idle."""
    from services.publisher import publish_content

    while True:
        try:
            async with SessionLocal() as db:
                due = (
                    await db.execute(
                        select(ContentQueue.id).where(
                            ContentQueue.status == "scheduled",
                            ContentQueue.scheduled_at <= datetime.now(timezone.utc),
                        )
                    )
                ).scalars().all()
            for cid in due:
                log.info("scheduler publishing content %s", cid)
                await publish_content(cid, "auto")
        except Exception:
            log.exception("scheduler tick failed")
        await asyncio.sleep(interval)


def start_scheduler() -> asyncio.Task | None:
    return spawn(scheduler_loop()) if settings.enable_scheduler else None
