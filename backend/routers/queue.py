from datetime import timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import ContentQueue, PostAnalytics
from schemas import AnalyticsOut, PublishRequest, QueueOut, QueuePatch
from services.publisher import PublishError, publish_content, sync_instagram_analytics, tiktok_publish_status

router = APIRouter(prefix="/api/queue", tags=["queue"])


@router.get("", response_model=list[QueueOut])
async def list_queue(status: str | None = None, db: AsyncSession = Depends(get_db)):
    q = select(ContentQueue).order_by(ContentQueue.scheduled_at.is_(None), ContentQueue.scheduled_at, ContentQueue.created_at.desc())
    if status:
        q = q.where(ContentQueue.status == status)
    return (await db.execute(q)).scalars().all()


@router.get("/{content_id}", response_model=QueueOut)
async def get_item(content_id: int, db: AsyncSession = Depends(get_db)):
    item = await db.get(ContentQueue, content_id)
    if not item:
        raise HTTPException(404, "Not found")
    return item


@router.patch("/{content_id}", response_model=QueueOut)
async def patch_item(content_id: int, patch: QueuePatch, db: AsyncSession = Depends(get_db)):
    item = await db.get(ContentQueue, content_id)
    if not item:
        raise HTTPException(404, "Not found")
    data = patch.model_dump(exclude_unset=True)
    if data.get("scheduled_at"):
        dt = data["scheduled_at"]
        data["scheduled_at"] = (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    for k, v in data.items():
        setattr(item, k, v)
    if "scheduled_at" in data and data["scheduled_at"] and "status" not in data and item.status == "draft":
        item.status = "scheduled"
    if item.status == "scheduled" and not item.scheduled_at:
        raise HTTPException(400, "A scheduled post needs scheduled_at")
    await db.commit()
    await db.refresh(item)
    return item


@router.delete("/{content_id}", status_code=204)
async def delete_item(content_id: int, db: AsyncSession = Depends(get_db)):
    item = await db.get(ContentQueue, content_id)
    if item:
        await db.delete(item)
        await db.commit()


@router.post("/{content_id}/publish", response_model=QueueOut)
async def publish(content_id: int, req: PublishRequest | None = None):
    try:
        return await publish_content(content_id, (req or PublishRequest()).target)
    except PublishError as e:
        raise HTTPException(400, str(e))


@router.get("/{content_id}/tiktok-status")
async def tiktok_status(content_id: int, db: AsyncSession = Depends(get_db)):
    item = await db.get(ContentQueue, content_id)
    pid = (item.platform_post_ids or {}).get("tiktok") if item else None
    if not pid:
        raise HTTPException(404, "Not pushed to TikTok yet")
    try:
        return await tiktok_publish_status(pid)
    except PublishError as e:
        raise HTTPException(400, str(e))


@router.post("/{content_id}/sync-analytics", response_model=AnalyticsOut)
async def sync_analytics(content_id: int):
    try:
        return await sync_instagram_analytics(content_id)
    except PublishError as e:
        raise HTTPException(400, str(e))


@router.get("/{content_id}/analytics", response_model=list[AnalyticsOut])
async def analytics(content_id: int, db: AsyncSession = Depends(get_db)):
    q = select(PostAnalytics).where(PostAnalytics.content_id == content_id).order_by(PostAnalytics.synced_at)
    return (await db.execute(q)).scalars().all()
