"""Publishing: Instagram Graph API (Reels + Carousels) and TikTok Content Posting API (Inbox drafts)."""
import asyncio
import logging
import math
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import select

from config import settings
from database import SessionLocal
from models import ContentQueue, PostAnalytics, SocialAccount
from services.storage import is_publicly_reachable, local_path_for

log = logging.getLogger(__name__)

TIKTOK_API = "https://open.tiktokapis.com"
TIKTOK_AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TIKTOK_SCOPES = "user.info.basic,video.upload"


class PublishError(RuntimeError):
    pass


def _full_caption(item: ContentQueue, max_tags: int) -> str:
    tags = [t if t.startswith("#") else f"#{t}" for t in (item.hashtags or [])][:max_tags]
    return "\n\n".join(x for x in [(item.caption or "").strip(), " ".join(tags)] if x)


# ================================================================== Instagram
async def _ig_credentials() -> tuple[str, str]:
    async with SessionLocal() as db:
        acct = (
            await db.execute(select(SocialAccount).where(SocialAccount.platform == "instagram").order_by(SocialAccount.id.desc()))
        ).scalars().first()
    token = (acct.access_token if acct and acct.access_token else None) or settings.instagram_access_token
    account_id = (acct.account_handle if acct and acct.account_handle and acct.account_handle.isdigit() else None) or settings.instagram_account_id
    if not token or not account_id:
        raise PublishError("Instagram is not configured: set INSTAGRAM_ACCESS_TOKEN and INSTAGRAM_ACCOUNT_ID")
    return token, account_id


def _ig_base() -> str:
    return f"https://{settings.instagram_graph_host}/{settings.instagram_graph_version}"


async def _ig_call(client: httpx.AsyncClient, method: str, path: str, token: str, **params) -> dict:
    params["access_token"] = token
    r = await (client.post(f"{_ig_base()}/{path}", data=params) if method == "POST" else client.get(f"{_ig_base()}/{path}", params=params))
    data = r.json()
    if r.status_code >= 400 or "error" in data:
        msg = data.get("error", {}).get("error_user_msg") or data.get("error", {}).get("message") or r.text
        raise PublishError(f"Instagram API: {msg}")
    return data


async def _ig_wait_ready(client: httpx.AsyncClient, container_id: str, token: str, timeout: int = 600) -> None:
    waited = 0
    while waited < timeout:
        status = (await _ig_call(client, "GET", container_id, token, fields="status_code,status")).get("status_code")
        if status == "FINISHED":
            return
        if status in {"ERROR", "EXPIRED"}:
            raise PublishError(f"Instagram media container {container_id} failed processing ({status})")
        await asyncio.sleep(5)
        waited += 5
    raise PublishError("Instagram media processing timed out")


async def publish_to_instagram(content_id: int) -> str:
    """Create media container(s), wait for processing, publish. Returns the permalink."""
    async with SessionLocal() as db:
        item = await db.get(ContentQueue, content_id)
        if not item:
            raise PublishError("content not found")
        urls = (item.media_urls or {}).get("instagram") or (item.media_urls or {}).get("tiktok") or []
        if not urls:
            raise PublishError("No rendered media for Instagram")
        bad = [u for u in urls if not is_publicly_reachable(u)]
        if bad:
            raise PublishError(
                "Instagram must download media from a public URL, but these are local: "
                f"{bad[0]}. Set PUBLIC_BASE_URL to your deployed API (or a tunnel), or configure R2."
            )
        token, ig_user = await _ig_credentials()
        caption = _full_caption(item, max_tags=30)

        async with httpx.AsyncClient(timeout=60) as client:
            if item.post_type == "video":
                container = await _ig_call(client, "POST", f"{ig_user}/media", token, media_type="REELS", video_url=urls[0], caption=caption, share_to_feed="true")
                creation_id = container["id"]
                await _ig_wait_ready(client, creation_id, token)
            elif len(urls) == 1:
                container = await _ig_call(client, "POST", f"{ig_user}/media", token, image_url=urls[0], caption=caption)
                creation_id = container["id"]
                await _ig_wait_ready(client, creation_id, token, timeout=120)
            else:
                children = []
                for u in urls[:10]:
                    child = await _ig_call(client, "POST", f"{ig_user}/media", token, image_url=u, is_carousel_item="true")
                    children.append(child["id"])
                for c in children:
                    await _ig_wait_ready(client, c, token, timeout=120)
                container = await _ig_call(client, "POST", f"{ig_user}/media", token, media_type="CAROUSEL", children=",".join(children), caption=caption)
                creation_id = container["id"]
                await _ig_wait_ready(client, creation_id, token, timeout=120)

            published = await _ig_call(client, "POST", f"{ig_user}/media_publish", token, creation_id=creation_id)
            media_id = published["id"]
            try:
                permalink = (await _ig_call(client, "GET", media_id, token, fields="permalink")).get("permalink", "")
            except PublishError:
                permalink = ""

        item.platform_post_ids = {**(item.platform_post_ids or {}), "instagram": media_id}
        item.published_url = permalink or item.published_url
        await db.commit()
        return permalink


# ================================================================== TikTok
def tiktok_authorize_url(state: str) -> str:
    q = httpx.QueryParams(
        client_key=settings.tiktok_client_key,
        scope=TIKTOK_SCOPES,
        response_type="code",
        redirect_uri=settings.tiktok_redirect_uri,
        state=state,
    )
    return f"{TIKTOK_AUTH_URL}?{q}"


async def _tiktok_token_request(data: dict) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            f"{TIKTOK_API}/v2/oauth/token/",
            data={"client_key": settings.tiktok_client_key, "client_secret": settings.tiktok_client_secret, **data},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
    body = r.json()
    if r.status_code >= 400 or "access_token" not in body:
        raise PublishError(f"TikTok OAuth: {body.get('error_description') or body}")
    return body


async def tiktok_exchange_code(code: str) -> SocialAccount:
    body = await _tiktok_token_request({"code": code, "grant_type": "authorization_code", "redirect_uri": settings.tiktok_redirect_uri})
    handle = body.get("open_id")
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(
                f"{TIKTOK_API}/v2/user/info/",
                params={"fields": "open_id,display_name"},
                headers={"Authorization": f"Bearer {body['access_token']}"},
            )
            handle = r.json().get("data", {}).get("user", {}).get("display_name") or handle
    except Exception:
        pass
    async with SessionLocal() as db:
        acct = SocialAccount(
            platform="tiktok",
            account_handle=handle,
            access_token=body["access_token"],
            refresh_token=body.get("refresh_token"),
            token_expires_at=datetime.now(timezone.utc) + timedelta(seconds=int(body.get("expires_in", 86400))),
        )
        db.add(acct)
        await db.commit()
        return acct


async def _tiktok_access_token() -> str:
    async with SessionLocal() as db:
        acct = (
            await db.execute(select(SocialAccount).where(SocialAccount.platform == "tiktok").order_by(SocialAccount.id.desc()))
        ).scalars().first()
        if not acct or not acct.access_token:
            raise PublishError("TikTok account not connected: open /api/auth/tiktok/login first")
        expires = acct.token_expires_at
        if expires and expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires and expires - timedelta(minutes=5) < datetime.now(timezone.utc):
            if not acct.refresh_token:
                raise PublishError("TikTok token expired: reconnect the account")
            body = await _tiktok_token_request({"grant_type": "refresh_token", "refresh_token": acct.refresh_token})
            acct.access_token = body["access_token"]
            acct.refresh_token = body.get("refresh_token", acct.refresh_token)
            acct.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(body.get("expires_in", 86400)))
            await db.commit()
        return acct.access_token


def _tiktok_check(r: httpx.Response) -> dict:
    body = r.json()
    err = body.get("error", {})
    if r.status_code >= 400 or (err and err.get("code") not in (None, "ok")):
        raise PublishError(f"TikTok API: {err.get('code')} {err.get('message') or r.text}")
    return body.get("data", {})


def _chunk_plan(size: int) -> tuple[int, int]:
    """TikTok FILE_UPLOAD rules: chunks 5-64MB, last chunk may be up to 128MB; files <5MB go in one chunk."""
    max_single = 64 * 1024 * 1024
    if size <= max_single:
        return size, 1
    chunk = 10 * 1024 * 1024
    return chunk, math.floor(size / chunk)


async def push_to_tiktok_inbox(content_id: int) -> str:
    """Upload to the creator's TikTok inbox/drafts. They finish the post in-app (adding trending audio there)."""
    async with SessionLocal() as db:
        item = await db.get(ContentQueue, content_id)
        if not item:
            raise PublishError("content not found")
        urls = (item.media_urls or {}).get("tiktok") or (item.media_urls or {}).get("instagram") or []
        if not urls:
            raise PublishError("No rendered media for TikTok")
        token = await _tiktok_access_token()
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}

        async with httpx.AsyncClient(timeout=300) as client:
            if item.post_type == "video":
                path = await local_path_for(urls[0])
                size = path.stat().st_size
                chunk_size, count = _chunk_plan(size)
                init = _tiktok_check(
                    await client.post(
                        f"{TIKTOK_API}/v2/post/publish/inbox/video/init/",
                        headers=headers,
                        json={"source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk_size, "total_chunk_count": count}},
                    )
                )
                publish_id, upload_url = init["publish_id"], init["upload_url"]
                with path.open("rb") as f:
                    for idx in range(count):
                        start = idx * chunk_size
                        end = size - 1 if idx == count - 1 else start + chunk_size - 1
                        f.seek(start)
                        data = f.read(end - start + 1)
                        r = await client.put(
                            upload_url,
                            content=data,
                            headers={"Content-Type": "video/mp4", "Content-Length": str(len(data)), "Content-Range": f"bytes {start}-{end}/{size}"},
                        )
                        if r.status_code not in (200, 201, 206):
                            raise PublishError(f"TikTok upload chunk {idx} failed: {r.status_code} {r.text[:300]}")
            else:
                # Photo posts only support PULL_FROM_URL, and the URL prefix must be verified in the TikTok developer portal.
                bad = [u for u in urls if not is_publicly_reachable(u)]
                if bad:
                    raise PublishError("TikTok photo posts pull from a verified public URL; set PUBLIC_BASE_URL/R2 and verify the domain")
                init = _tiktok_check(
                    await client.post(
                        f"{TIKTOK_API}/v2/post/publish/content/init/",
                        headers=headers,
                        json={
                            "post_info": {"title": (item.title or "")[:90], "description": _full_caption(item, max_tags=30)[:4000]},
                            "source_info": {"source": "PULL_FROM_URL", "photo_cover_index": 0, "photo_images": urls[:35]},
                            "post_mode": "MEDIA_UPLOAD",
                            "media_type": "PHOTO",
                        },
                    )
                )
                publish_id = init["publish_id"]

        item.platform_post_ids = {**(item.platform_post_ids or {}), "tiktok": publish_id}
        await db.commit()
        return publish_id


async def tiktok_publish_status(publish_id: str) -> dict:
    token = await _tiktok_access_token()
    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(
            f"{TIKTOK_API}/v2/post/publish/status/fetch/",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
            json={"publish_id": publish_id},
        )
    return _tiktok_check(r)


# ================================================================== orchestration
async def publish_content(content_id: int, target: str = "auto") -> ContentQueue:
    """Run the right publisher(s), then update status. `target`: instagram | tiktok | auto (follows item.platform)."""
    async with SessionLocal() as db:
        item = await db.get(ContentQueue, content_id)
        if not item:
            raise PublishError("content not found")
        platforms = (["instagram", "tiktok"] if item.platform == "both" else [item.platform]) if target == "auto" else [target]

    errors: list[str] = []
    for p in platforms:
        try:
            if p == "instagram":
                await publish_to_instagram(content_id)
            else:
                await push_to_tiktok_inbox(content_id)
        except Exception as e:
            log.exception("publish %s to %s failed", content_id, p)
            errors.append(f"{p}: {e}")

    async with SessionLocal() as db:
        item = await db.get(ContentQueue, content_id)
        wanted = ["instagram", "tiktok"] if item.platform == "both" else [item.platform]
        done = set((item.platform_post_ids or {}).keys())
        if errors:
            item.status = "failed"
            item.last_error = "\n".join(errors)
        else:
            item.last_error = None
            if all(w in done for w in wanted):
                item.status = "published"
        await db.commit()
        await db.refresh(item)
        return item


async def sync_instagram_analytics(content_id: int) -> PostAnalytics:
    async with SessionLocal() as db:
        item = await db.get(ContentQueue, content_id)
        media_id = (item.platform_post_ids or {}).get("instagram") if item else None
        if not media_id:
            raise PublishError("This post has no Instagram media id yet")
        token, _ = await _ig_credentials()
        async with httpx.AsyncClient(timeout=30) as client:
            fields = await _ig_call(client, "GET", media_id, token, fields="like_count,comments_count")
            views = shares = 0
            try:
                ins = await _ig_call(client, "GET", f"{media_id}/insights", token, metric="views,shares")
                vals = {m["name"]: (m.get("values") or [{}])[0].get("value", 0) for m in ins.get("data", [])}
                views, shares = int(vals.get("views", 0)), int(vals.get("shares", 0))
            except PublishError as e:
                log.info("insights unavailable for %s: %s", media_id, e)
        row = PostAnalytics(
            content_id=content_id,
            views=views,
            likes=int(fields.get("like_count", 0)),
            comments=int(fields.get("comments_count", 0)),
            shares=shares,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row
