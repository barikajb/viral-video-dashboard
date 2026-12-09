"""Algorithm Radar: find outlier posts in a niche and score them by engagement velocity."""
import asyncio
import logging
import statistics
from datetime import timedelta

from sqlalchemy import select

from config import settings
from database import SessionLocal
from models import ViralBenchmark
from services.storage import cache_remote

log = logging.getLogger(__name__)


def _clean_tag(tag: str) -> str:
    return tag.strip().lstrip("#").replace(" ", "").lower()


def _g(d: dict, *path, default=None):
    for p in path:
        if not isinstance(d, dict):
            return default
        d = d.get(p)
    return d if d is not None else default


# ------------------------------------------------------------------ normalisers
def _normalize_tiktok(it: dict, tag: str) -> dict | None:
    url = it.get("webVideoUrl") or it.get("url")
    if not url:
        return None
    music = it.get("musicMeta") or {}
    audio_title = " — ".join(x for x in [music.get("musicName"), music.get("musicAuthor")] if x) or None
    return {
        "platform": "tiktok",
        "niche_tag": tag,
        "source_url": url,
        "cover_url": _g(it, "videoMeta", "coverUrl") or _g(it, "videoMeta", "originalCoverUrl"),
        "video_url": (it.get("mediaUrls") or [None])[0],
        "caption": it.get("text") or "",
        "hashtags": [f"#{h['name']}" for h in it.get("hashtags", []) if isinstance(h, dict) and h.get("name")],
        "audio_title": audio_title,
        "audio_id": str(music.get("musicId")) if music.get("musicId") else None,
        "views": int(it.get("playCount") or 0),
        "likes": int(it.get("diggCount") or 0),
        "comments": int(it.get("commentCount") or 0),
        "shares": int(it.get("shareCount") or 0),
        "saves": int(it.get("collectCount") or 0),
        "creator_followers": int(_g(it, "authorMeta", "fans", default=0) or 0),
        "creator_handle": _g(it, "authorMeta", "name"),
    }


def _normalize_instagram(it: dict, tag: str) -> dict | None:
    url = it.get("url") or (f"https://www.instagram.com/p/{it['shortCode']}/" if it.get("shortCode") else None)
    if not url:
        return None
    music = it.get("musicInfo") or {}
    audio_title = " — ".join(x for x in [music.get("song_name"), music.get("artist_name")] if x) or None
    tags = it.get("hashtags") or []
    return {
        "platform": "instagram",
        "niche_tag": tag,
        "source_url": url,
        "cover_url": it.get("displayUrl"),
        "video_url": it.get("videoUrl"),
        "caption": it.get("caption") or "",
        "hashtags": [t if t.startswith("#") else f"#{t}" for t in tags if isinstance(t, str)],
        "audio_title": audio_title,
        "audio_id": str(music.get("audio_id")) if music.get("audio_id") else None,
        "views": int(it.get("videoPlayCount") or it.get("videoViewCount") or 0),
        "likes": max(int(it.get("likesCount") or 0), 0),  # -1 when hidden
        "comments": int(it.get("commentsCount") or 0),
        "shares": int(it.get("sharesCount") or 0),
        "saves": 0,
        "creator_followers": int(it.get("ownerFollowersCount") or 0),
        "creator_handle": it.get("ownerUsername"),
    }


# ------------------------------------------------------------------ scoring
def score_engagement_velocity(rows: list[dict]) -> None:
    """Annotate rows in place with `engagement_velocity`.

    reach_ratio      = views / max(creator_followers, 1)   -> how far past its own audience it travelled
                       (when follower count is unknown, views relative to the batch median instead)
    share_save_ratio = (shares + saves) / max(likes, 1)    -> "send-to-a-friend" signal the algorithm weights heavily
    velocity         = reach_ratio * (1 + share_save_ratio)
    """
    reach = [r["views"] or r["likes"] for r in rows]
    median = statistics.median([v for v in reach if v > 0] or [1])
    for r, metric in zip(rows, reach):
        if r["creator_followers"] > 0 and r["views"] > 0:
            reach_ratio = r["views"] / max(r["creator_followers"], 1)
        else:
            reach_ratio = metric / max(median, 1)
        share_save = (r["shares"] + r.get("saves", 0)) / max(r["likes"], 1)
        r["engagement_velocity"] = round(reach_ratio * (1 + share_save), 4)


# ------------------------------------------------------------------ scrapers
async def _apify_run(actor: str, run_input: dict) -> list[dict]:
    from apify_client import ApifyClientAsync

    client = ApifyClientAsync(settings.apify_api_token)
    run = await client.actor(actor).call(
        run_input=run_input,
        max_items=settings.scan_results_per_query,  # caps pay-per-result actor cost
        run_timeout=timedelta(minutes=5),
        wait_duration=timedelta(minutes=6),
    )
    if run is None:
        raise RuntimeError(f"Apify actor {actor} did not return a run")
    dataset_id = run["defaultDatasetId"] if isinstance(run, dict) else run.default_dataset_id
    page = await client.dataset(dataset_id).list_items(limit=500)
    return list(page.items)


async def _scrape_apify(tag: str, platform: str) -> list[dict]:
    n = settings.scan_results_per_query
    if platform == "tiktok":
        items = await _apify_run(
            settings.apify_tiktok_actor,
            {"hashtags": [tag], "resultsPerPage": n, "shouldDownloadVideos": False, "shouldDownloadCovers": False},
        )
        rows = [_normalize_tiktok(i, tag) for i in items]
    else:
        items = await _apify_run(settings.apify_instagram_actor, {"hashtags": [tag], "resultsLimit": n})
        rows = [_normalize_instagram(i, tag) for i in items]
    return [r for r in rows if r]


async def _scrape_playwright(tag: str, platform: str) -> list[dict]:
    """Fallback stub for when Apify isn't configured or fails.

    TikTok/Instagram aggressively block headless browsers and require login for hashtag
    pages, so this only verifies Playwright is available and returns nothing. To make it
    real: launch a persistent context with a logged-in profile, open
    https://www.tiktok.com/tag/<tag> (or https://www.instagram.com/explore/tags/<tag>/),
    listen to `page.on("response")` for the item_list / graphql JSON, and map items through
    `_normalize_tiktok` / `_normalize_instagram`.
    """
    try:
        from playwright.async_api import async_playwright  # noqa: F401
    except ImportError:
        log.warning("Playwright not installed; fallback scraper unavailable")
        return []
    log.warning("Playwright fallback for #%s on %s is a stub; returning no results", tag, platform)
    return []


async def _scan_one(tag: str, platform: str) -> list[dict]:
    if settings.apify_api_token:
        try:
            return await _scrape_apify(tag, platform)
        except Exception as e:
            log.exception("Apify scrape failed for %s/%s: %s", platform, tag, e)
    return await _scrape_playwright(tag, platform)


# ------------------------------------------------------------------ public API
async def fetch_viral_niche(niche_tag: str, platform: str) -> list[int]:
    """Scrape a niche, score by engagement velocity, upsert the top outliers. Returns benchmark ids, best first."""
    tag = _clean_tag(niche_tag)
    platforms = ["tiktok", "instagram"] if platform == "both" else [platform]
    results = await asyncio.gather(*(_scan_one(tag, p) for p in platforms))

    saved: list[tuple[float, int]] = []
    async with SessionLocal() as db:
        for rows in results:
            if not rows:
                continue
            # de-dupe within batch
            rows = list({r["source_url"]: r for r in rows}.values())
            score_engagement_velocity(rows)
            rows.sort(key=lambda r: r["engagement_velocity"], reverse=True)
            for r in rows[: settings.scan_keep_top]:
                r.pop("saves", None)
                existing = (await db.execute(select(ViralBenchmark).where(ViralBenchmark.source_url == r["source_url"]))).scalar_one_or_none()
                r["cover_url"] = await cache_remote(r["cover_url"], "covers")
                if existing:
                    for k, v in r.items():
                        setattr(existing, k, v)
                    bm = existing
                else:
                    bm = ViralBenchmark(**r)
                    db.add(bm)
                await db.flush()
                saved.append((bm.engagement_velocity, bm.id))
        await db.commit()

    saved.sort(reverse=True)
    return [i for _, i in saved]

