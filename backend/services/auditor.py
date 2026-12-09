"""Viral Auditor: download a benchmark post, extract hook frames + audio, and have Gemini reverse-engineer it."""
import asyncio
import logging
import shutil
import tempfile
from pathlib import Path

import httpx

from database import SessionLocal
from models import ViralBenchmark
from schemas import ViralBlueprint
from services import ai
from services.media_tools import extract_audio, extract_keyframes, probe_duration

log = logging.getLogger(__name__)

MAX_DOWNLOAD_BYTES = 200 * 1024 * 1024

AUDIT_PROMPT = """You are auditing a viral {platform} post in the "{niche}" niche to reverse-engineer why it worked.

Metrics: {views:,} views, {likes:,} likes, {comments:,} comments, {shares:,} shares, creator followers: {followers:,}.
Engagement velocity score: {velocity:.2f} (views relative to follower base, boosted by share/save rate).
Audio used: {audio}
Caption: {caption}
Hashtags: {hashtags}
Speech transcript: {transcript}

{frames_note}

Produce a ViralBlueprint:
- visual_hook: exactly what is on screen in 0-3s (framing, motion, text overlay, pattern interrupt) and why it stops the scroll.
- wording_formula: the reusable hook/caption formula with [placeholders], quoting the original wording.
- hashtag_mix: 5-12 hashtags mixing broad reach, niche, and micro/local tags (each starting with #).
- audio_pattern: audio type (trending sound / voiceover / original), energy, approximate BPM feel, where cuts land on the beat.
- replication_steps: 4-8 concrete shot-by-shot steps a small business could follow with their own footage.
"""


async def _download(url: str, dest: Path) -> Path | None:
    try:
        async with httpx.AsyncClient(timeout=60, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
            async with client.stream("GET", url) as r:
                r.raise_for_status()
                if "video" not in r.headers.get("content-type", "video"):
                    return None
                size = 0
                with dest.open("wb") as f:
                    async for chunk in r.aiter_bytes():
                        size += len(chunk)
                        if size > MAX_DOWNLOAD_BYTES:
                            return None
                        f.write(chunk)
        return dest if dest.stat().st_size > 10_000 else None
    except Exception as e:
        log.info("direct download failed (%s): %s", url[:80], e)
        return None


def _ytdlp(url: str, out_dir: Path) -> Path | None:
    import yt_dlp

    opts = {
        "outtmpl": str(out_dir / "source.%(ext)s"),
        "format": "mp4/bestvideo*+bestaudio/best",
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "max_filesize": MAX_DOWNLOAD_BYTES,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as e:
        log.info("yt-dlp failed for %s: %s", url, e)
        return None
    files = sorted(out_dir.glob("source.*"))
    return files[0] if files else None


async def download_media(bm: ViralBenchmark, work: Path) -> Path | None:
    if bm.video_url:
        got = await _download(bm.video_url, work / "source.mp4")
        if got:
            return got
    return await asyncio.to_thread(_ytdlp, bm.source_url, work)


async def audit_viral_post(benchmark_id: int) -> dict:
    async with SessionLocal() as db:
        bm = await db.get(ViralBenchmark, benchmark_id)
        if not bm:
            raise ValueError(f"benchmark {benchmark_id} not found")

        work = Path(tempfile.mkdtemp(prefix=f"audit_{benchmark_id}_"))
        try:
            frames: list[bytes] = []
            transcript = ""
            audio_bytes: bytes | None = None

            video = await download_media(bm, work)
            if video:
                duration = await probe_duration(video)
                for f in await extract_keyframes(video, work, duration):
                    frames.append(f.read_bytes())
                audio = await extract_audio(video, work / "audio.mp3")
                if audio:
                    transcript = await ai.transcribe(audio)
                    if not transcript and audio.stat().st_size < 8 * 1024 * 1024:
                        audio_bytes = audio.read_bytes()  # let Gemini listen directly
            elif bm.cover_url:
                try:
                    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
                        r = await client.get(bm.cover_url)
                        r.raise_for_status()
                        frames.append(r.content)
                except Exception:
                    pass

            if frames:
                frames_note = (
                    f"Attached are {len(frames)} keyframes in time order; the first ~6 are sampled from 0-3s (the hook window)."
                    if video
                    else "Only the cover image could be retrieved; it is attached."
                )
            else:
                frames_note = "No frames could be retrieved; infer from caption, metrics and audio."
            if audio_bytes:
                frames_note += " The audio track is attached too: transcribe any speech and describe the sound."

            prompt = AUDIT_PROMPT.format(
                platform=bm.platform,
                niche=bm.niche_tag,
                views=bm.views,
                likes=bm.likes,
                comments=bm.comments,
                shares=bm.shares,
                followers=bm.creator_followers,
                velocity=bm.engagement_velocity,
                audio=bm.audio_title or "unknown",
                caption=(bm.caption or "")[:2000],
                hashtags=" ".join(bm.hashtags or []),
                transcript=transcript[:3000] or "(none / not available)",
                frames_note=frames_note,
            )
            blueprint = await ai.structured(prompt, ViralBlueprint, images=frames, audio=audio_bytes, prefer="gemini")
            result = blueprint.model_dump()
            result["transcript"] = transcript
            result["source"] = "video" if video else ("cover" if frames else "metadata")
            bm.audit_json = result
            await db.commit()
            return result
        finally:
            shutil.rmtree(work, ignore_errors=True)
