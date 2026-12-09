from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db
from models import ViralBenchmark
from schemas import BenchmarkOut, ScanJob, ScanRequest
from services import jobs

router = APIRouter(prefix="/api/radar", tags=["radar"])


@router.post("/scan", response_model=ScanJob, status_code=202)
async def scan(req: ScanRequest) -> ScanJob:
    """Kick off discovery + auto-audit of the top outliers. Poll GET /api/radar/scan/{job_id}."""
    job = jobs.new_scan_job()
    audit_top = settings.scan_audit_top if req.audit_top is None else req.audit_top
    jobs.spawn(jobs.run_scan(job, req.niche_tag, req.platform, audit_top))
    return job


@router.get("/scan/{job_id}", response_model=ScanJob)
async def scan_status(job_id: str) -> ScanJob:
    job = jobs.SCAN_JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Unknown scan job (the server may have restarted)")
    return job


@router.get("/benchmarks", response_model=list[BenchmarkOut])
async def list_benchmarks(
    platform: str | None = None,
    niche: str | None = None,
    audited_only: bool = False,
    limit: int = Query(60, le=500),
    db: AsyncSession = Depends(get_db),
):
    q = select(ViralBenchmark).order_by(ViralBenchmark.engagement_velocity.desc()).limit(limit)
    if platform and platform != "both":
        q = q.where(ViralBenchmark.platform == platform)
    if niche:
        q = q.where(ViralBenchmark.niche_tag == niche.strip().lstrip("#").lower())
    if audited_only:
        q = q.where(ViralBenchmark.audit_json.is_not(None))
    return (await db.execute(q)).scalars().all()


@router.get("/benchmarks/{benchmark_id}", response_model=BenchmarkOut)
async def get_benchmark(benchmark_id: int, db: AsyncSession = Depends(get_db)):
    bm = await db.get(ViralBenchmark, benchmark_id)
    if not bm:
        raise HTTPException(404, "Benchmark not found")
    return bm


@router.post("/benchmarks/{benchmark_id}/audit", response_model=BenchmarkOut)
async def reaudit(benchmark_id: int, db: AsyncSession = Depends(get_db)):
    from services.auditor import audit_viral_post

    try:
        await audit_viral_post(benchmark_id)
    except ValueError as e:
        raise HTTPException(404, str(e))
    except Exception as e:
        raise HTTPException(502, f"Audit failed: {e}")
    bm = await db.get(ViralBenchmark, benchmark_id)
    await db.refresh(bm)
    return bm


@router.delete("/benchmarks/{benchmark_id}", status_code=204)
async def delete_benchmark(benchmark_id: int, db: AsyncSession = Depends(get_db)):
    bm = await db.get(ViralBenchmark, benchmark_id)
    if bm:
        await db.delete(bm)
        await db.commit()
