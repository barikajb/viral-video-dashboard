"""FFmpeg + Pillow helpers shared by the auditor and generator.

FFmpeg runs via subprocess in a worker thread (not asyncio subprocesses) so it also works
under uvicorn --reload on Windows, which uses a selector event loop without subprocess support.
"""
import asyncio
import json
import shutil
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
FFPROBE = shutil.which("ffprobe") or "ffprobe"

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi", ".3gp"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".heif"}


class FFmpegError(RuntimeError):
    pass


def is_video(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTS


def _run(args: list[str], timeout: int = 600) -> subprocess.CompletedProcess:
    proc = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise FFmpegError(f"{Path(args[0]).name} failed: {proc.stderr[-1500:]}")
    return proc


async def ffmpeg(*args: str, timeout: int = 600) -> None:
    await asyncio.to_thread(_run, [FFMPEG, "-hide_banner", "-loglevel", "error", "-y", *args], timeout)


async def probe_duration(path: Path) -> float:
    proc = await asyncio.to_thread(
        _run, [FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)], 60
    )
    try:
        return float(json.loads(proc.stdout)["format"]["duration"])
    except (KeyError, ValueError):
        return 0.0


async def has_audio_stream(path: Path) -> bool:
    proc = await asyncio.to_thread(
        _run, [FFPROBE, "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "json", str(path)], 60
    )
    return bool(json.loads(proc.stdout).get("streams"))


# ---------------------------------------------------------------- keyframes / audio
async def extract_keyframes(video: Path, out_dir: Path, duration: float, max_frames: int = 10) -> list[Path]:
    """Dense sampling across the 0-3s hook window, then sparse samples for the rest."""
    hook_times = [0.0, 0.5, 1.0, 1.5, 2.0, 3.0]
    rest: list[float] = []
    if duration > 4:
        n = max_frames - len(hook_times)
        step = (duration - 3.5) / (n + 1)
        rest = [round(3.5 + step * (i + 1), 2) for i in range(n)]
    times = [t for t in hook_times + rest if t < max(duration - 0.05, 0.1)]
    frames: list[Path] = []
    for i, t in enumerate(times):
        out = out_dir / f"frame_{i:02d}_{t:.1f}s.jpg"
        try:
            await ffmpeg("-ss", f"{t}", "-i", str(video), "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "4", str(out))
            if out.exists():
                frames.append(out)
        except FFmpegError:
            continue
    return frames


async def extract_audio(video: Path, out: Path) -> Path | None:
    if not await has_audio_stream(video):
        return None
    await ffmpeg("-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(out))
    return out


# ---------------------------------------------------------------- fonts / text overlays
_FONT_CANDIDATES = [
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for f in _FONT_CANDIDATES:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size=size)


def _strip_emoji(text: str) -> str:
    """Overlay fonts have no emoji glyphs (they render as boxes), so drop emoji / pictographs / variation selectors."""
    out = []
    for ch in text:
        cp = ord(ch)
        if cp > 0xFFFF or 0x2600 <= cp <= 0x27BF or 0x2B00 <= cp <= 0x2BFF or cp in (0xFE0F, 0x200D, 0x20E3):
            continue
        out.append(ch)
    return " ".join("".join(out).split())


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    words, lines, line = text.split(), [], ""
    for w in words:
        trial = f"{line} {w}".strip()
        if draw.textlength(trial, font=font) <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = w
    if line:
        lines.append(line)
    return lines or [""]


def draw_text_block(
    canvas: Image.Image,
    text: str,
    *,
    center_y_ratio: float,
    font_size: int,
    box: bool = True,
    max_width_ratio: float = 0.84,
) -> None:
    """Centered, wrapped, stroked text with an optional rounded translucent backing box (RGBA canvas)."""
    text = _strip_emoji(text)
    if not text.strip():
        return
    W, H = canvas.size
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = load_font(font_size)
    lines = _wrap(draw, text.strip(), font, int(W * max_width_ratio))
    line_h = int(font_size * 1.22)
    block_h = line_h * len(lines)
    top = int(H * center_y_ratio - block_h / 2)
    widest = max(draw.textlength(l, font=font) for l in lines)
    if box:
        pad = int(font_size * 0.55)
        draw.rounded_rectangle(
            (W / 2 - widest / 2 - pad, top - pad, W / 2 + widest / 2 + pad, top + block_h + pad * 0.6),
            radius=int(font_size * 0.5),
            fill=(10, 10, 12, 175),
        )
    for i, l in enumerate(lines):
        w = draw.textlength(l, font=font)
        draw.text(
            ((W - w) / 2, top + i * line_h),
            l,
            font=font,
            fill=(255, 255, 255, 255),
            stroke_width=max(2, font_size // 18),
            stroke_fill=(0, 0, 0, 255),
        )
    canvas.alpha_composite(overlay)


def hook_overlay_png(text: str, out: Path, size: tuple[int, int] = (1080, 1920)) -> Path:
    """Transparent PNG with the hook text placed inside TikTok/Reels safe zone (upper third)."""
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw_text_block(img, textwrap.shorten(text, 120, placeholder="…"), center_y_ratio=0.24, font_size=78)
    img.save(out)
    return out


def open_oriented(path: Path) -> Image.Image:
    """Open an image honouring EXIF rotation (phone photos)."""
    img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def cover_crop(img: Image.Image, size: tuple[int, int]) -> Image.Image:
    return ImageOps.fit(img, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.45))
