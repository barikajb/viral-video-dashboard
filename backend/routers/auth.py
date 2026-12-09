import secrets

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db
from models import SocialAccount
from services.publisher import PublishError, tiktok_authorize_url, tiktok_exchange_code

router = APIRouter(prefix="/api/auth", tags=["auth"])

_STATES: set[str] = set()


@router.get("/tiktok/login")
async def tiktok_login():
    if not settings.tiktok_client_key:
        raise HTTPException(400, "TIKTOK_CLIENT_KEY is not set")
    state = secrets.token_urlsafe(16)
    _STATES.add(state)
    return RedirectResponse(tiktok_authorize_url(state))


@router.get("/tiktok/callback")
async def tiktok_callback(code: str | None = None, state: str | None = None, error: str | None = None):
    target = f"{settings.frontend_url.rstrip('/')}/queue"
    if error or not code:
        return RedirectResponse(f"{target}?tiktok=error")
    if state not in _STATES:
        raise HTTPException(400, "Invalid OAuth state")
    _STATES.discard(state)
    try:
        await tiktok_exchange_code(code)
    except PublishError:
        return RedirectResponse(f"{target}?tiktok=error")
    return RedirectResponse(f"{target}?tiktok=connected")


@router.get("/status")
async def status(db: AsyncSession = Depends(get_db)):
    tiktok = (
        await db.execute(select(SocialAccount).where(SocialAccount.platform == "tiktok").order_by(SocialAccount.id.desc()))
    ).scalars().first()
    return {
        "instagram": {"configured": bool(settings.instagram_access_token and settings.instagram_account_id)},
        "tiktok": {
            "configured": bool(settings.tiktok_client_key),
            "connected": bool(tiktok and tiktok.access_token),
            "handle": tiktok.account_handle if tiktok else None,
        },
        "apify": bool(settings.apify_api_token),
        "gemini": bool(settings.gemini_api_key),
        "groq": bool(settings.groq_api_key),
        "public_media": settings.r2_enabled or not any(h in settings.public_base_url for h in ("localhost", "127.0.0.1")),
    }
