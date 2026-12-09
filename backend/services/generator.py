"""AI Content Studio: write copy from a blueprint and render a 9:16 video or carousel from raw job-site media."""
import asyncio
import json
import logging
import shutil
import tempfile
from pathlib import Path

from config import settings
from database import SessionLocal
from models import ContentQueue, ViralBenchmark
from schemas import GeneratedCopy
from services import ai
from services.media_tools import (
    cover_crop,
    draw_text_block,
    ffmpeg,
    hook_overlay_png,
    is_video,
    open_oriented,
    probe_duration,
)
from services.storage import store_file

log = logging.getLogger(__name__)

W, H, FPS = 1080, 1920, 30
IG_CAROUSEL = (1080, 1350)
TT_CAROUSEL = (1080, 1920)
MIN_VIDEO_SECONDS = 7.0
MAX_VIDEO_SECONDS = 60.0

COPY_PROMPT = """Write a {post_type} post for {platform} about the following real job / topic.

Business context and notes from the creator:
{notes}

Number of media files the creator uploaded: {n_media} ({media_kinds}).

{blueprint_section}

Requirements:
- hooks: 3 on-screen hook lines (max ~8 words each) that follow the wording formula but are about THIS job.
- captions: 3 caption variations (short punchy / storytelling / call-to-action). No hashtags inside captions.
- hashtags: 8-15 hashtags following the audited hashtag mix, adapted to this business (each starting with #).
- recommended_song: a currently trending or format-appropriate sound (song — artist), ideally the benchmark's audio if it fits.
- audio_reason: one sentence on why that audio fits.
- bpm: tempo of the recommended song (integer, used to time the cuts).
- voiceover_script: a natural 10-20 second voiceover (first person, conversational).
- slide_texts: {n_slides} short captions (max ~10 words) for carousel slides after the hook slide.
- title: a short internal title for the content queue.
"""


def _blueprint_section(bm: ViralBenchmark | None) -> str:
    if not bm:
        return "No benchmark selected: use proven short-form best practices (pattern-interrupt hook, before/after, payoff at the end)."
    audit = bm.audit_json or {}
    return (
        f"Clone the formula of this viral {bm.platform} benchmark (engagement velocity {bm.engagement_velocity:.2f}):\n"
        f"- Original caption: {(bm.caption or '')[:600]}\n"
        f"- Original audio: {bm.audio_title or 'unknown'}\n"
        f"- Original hashtags: {' '.join(bm.hashtags or [])}\n"
        f"- Audit blueprint: {json.dumps({k: audit.get(k) for k in ('visual_hook', 'wording_formula', 'hashtag_mix', 'audio_pattern', 'replication_steps')}, ensure_ascii=False)}"
    )


# ------------------------------------------------------------------ video
async def _normalize_segment(src: Path, dur: float, out: Path) -> None:
    frames = max(int(dur * FPS), 1)
    if is_video(src):
        await ffmpeg(
            "-stream_loop", "-1", "-i", str(src), "-t", f"{dur:.3f}",
            "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},format=yuv420p",
            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out),
        )
    else:
        # Re-save through Pillow first so phone EXIF rotation is respected
        prepared = out.with_suffix(".jpg")
        try:
            await asyncio.to_thread(lambda: cover_crop(open_oriented(src), (W, H)).save(prepared, quality=92))
            src_img = prepared
        except Exception:
            src_img = src
        await ffmpeg(
            "-i", str(src_img),
            "-vf", (
                f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                f"zoompan=z='min(zoom+0.0012,1.12)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},"
                "format=yuv420p"
            ),
            "-frames:v", str(frames), "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out),
        )


async def _tts(text: str, out: Path) -> Path | None:
    if not text.strip():
        return None
    try:
        import edge_tts

        await edge_tts.Communicate(text, settings.tts_voice).save(str(out))
        return out if out.exists() and out.stat().st_size > 1000 else None
    except Exception as e:
        log.warning("Edge-TTS failed, rendering without voiceover: %s", e)
        return None


async def render_video(media: list[Path], hook: str, bpm: int, voiceover_text: str | None, work: Path) -> Path:
    """Beat-synced cuts: clips hold 4 beats, photos 2 beats, looping the inputs until the target length."""
    beat = 60.0 / max(min(bpm or 120, 200), 60)
    vo = await _tts(voiceover_text, work / "vo.mp3") if voiceover_text else None
    target = MIN_VIDEO_SECONDS
    if vo:
        target = max(target, await probe_duration(vo) + 0.6)
    target = min(target, MAX_VIDEO_SECONDS)

    plan: list[tuple[Path, float]] = []
    total, i = 0.0, 0
    while total < target or i < len(media):
        src = media[i % len(media)]
        dur = beat * (4 if is_video(src) else 2)
        while dur < 0.9:  # very fast tempos: keep each shot readable
            dur += beat * 2
        plan.append((src, dur))
        total += dur
        i += 1
        if i > 200:
            break

    segs: list[Path] = []
    for n, (src, dur) in enumerate(plan):
        seg = work / f"seg_{n:03d}.mp4"
        await _normalize_segment(src, dur, seg)
        segs.append(seg)

    concat_list = work / "concat.txt"
    concat_list.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs), encoding="utf-8")
    joined = work / "joined.mp4"
    await ffmpeg("-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(joined))

    overlay = hook_overlay_png(hook, work / "hook.png", (W, H))
    out = work / "final.mp4"
    audio_in = ["-i", str(vo)] if vo else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    await ffmpeg(
        "-i", str(joined), "-i", str(overlay), *audio_in,
        "-filter_complex", "[0:v][1:v]overlay=0:0:enable='between(t,0,3.5)'[v];[2:a]apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", str(out),
    )
    return out


# ------------------------------------------------------------------ carousel
def render_carousel(images: list[Path], hook: str, slide_texts: list[str], size: tuple[int, int], work: Path, prefix: str) -> list[Path]:
    out: list[Path] = []
    for n, src in enumerate(images[:10] if size == IG_CAROUSEL else images[:35]):
        img = cover_crop(open_oriented(src), size).convert("RGBA")
        if n == 0:
            draw_text_block(img, hook, center_y_ratio=0.22, font_size=86)
        else:
            txt = slide_texts[n - 1] if n - 1 < len(slide_texts) else ""
            draw_text_block(img, txt, center_y_ratio=0.86, font_size=54)
        path = work / f"{prefix}_{n:02d}.jpg"
        img.convert("RGB").save(path, "JPEG", quality=92)  # IG carousel requires JPEG
        out.append(path)
    return out


async def _video_frame_as_image(src: Path, work: Path, n: int) -> Path:
    out = work / f"still_{n:02d}.jpg"
    dur = await probe_duration(src)
    await ffmpeg("-ss", f"{min(1.0, dur / 2):.2f}", "-i", str(src), "-frames:v", "1", "-q:v", "2", str(out))
    return out


# ------------------------------------------------------------------ public API
async def generate_content_from_blueprint(
    benchmark_id: int | None,
    uploaded_media_paths: list[str],
    topic_notes: str,
    post_type: str = "video",
    platform: str = "both",
    voiceover: bool = False,
) -> int:
    media = [Path(p) for p in uploaded_media_paths]
    if not media:
        raise ValueError("Upload at least one photo or clip")

    async with SessionLocal() as db:
        bm = await db.get(ViralBenchmark, benchmark_id) if benchmark_id else None
        kinds = f"{sum(is_video(m) for m in media)} video clips, {sum(not is_video(m) for m in media)} photos"
        prompt = COPY_PROMPT.format(
            post_type="short vertical video" if post_type == "video" else "photo carousel",
            platform={"both": "TikTok and Instagram Reels", "tiktok": "TikTok", "instagram": "Instagram"}[platform],
            notes=topic_notes or "(none provided)",
            n_media=len(media),
            media_kinds=kinds,
            blueprint_section=_blueprint_section(bm),
            n_slides=max(len(media) - 1, 0),
        )
        copy = await ai.structured(prompt, GeneratedCopy, prefer="groq")
        hook = copy.hooks[0] if copy.hooks else copy.title

        work = Path(tempfile.mkdtemp(prefix="studio_"))
        try:
            media_urls: dict[str, list[str]] = {}
            folder = f"posts/{work.name}"
            if post_type == "video":
                video = await render_video(media, hook, copy.bpm, copy.voiceover_script if voiceover else None, work)
                url = await store_file(video, folder, "post.mp4")
                media_urls = {p: [url] for p in (["instagram", "tiktok"] if platform == "both" else [platform])}
            else:
                stills = [m if not is_video(m) else await _video_frame_as_image(m, work, i) for i, m in enumerate(media)]
                targets = ["instagram", "tiktok"] if platform == "both" else [platform]
                for t in targets:
                    size = IG_CAROUSEL if t == "instagram" else TT_CAROUSEL
                    slides = await asyncio.to_thread(render_carousel, stills, hook, copy.slide_texts, size, work, t)
                    media_urls[t] = [await store_file(s, folder, s.name) for s in slides]

            item = ContentQueue(
                benchmark_id=bm.id if bm else None,
                title=copy.title[:255],
                platform=platform,
                post_type=post_type,
                caption=copy.captions[0] if copy.captions else "",
                hashtags=copy.hashtags,
                recommended_song=copy.recommended_song,
                media_urls=media_urls,
                status="draft",
                variations={
                    "captions": copy.captions,
                    "hooks": copy.hooks,
                    "bpm": copy.bpm,
                    "audio_reason": copy.audio_reason,
                    "voiceover_script": copy.voiceover_script,
                    "slide_texts": copy.slide_texts,
                },
            )
            db.add(item)
            await db.commit()
            return item.id
        finally:
            shutil.rmtree(work, ignore_errors=True)
