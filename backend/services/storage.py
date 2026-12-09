"""Media storage: local MEDIA_DIR (served at /media) or Cloudflare R2 when configured.

Instagram's Graph API pulls media from a *public* URL, so in production either
PUBLIC_BASE_URL must point at this API's public address, or R2 must be configured.
"""
import asyncio
import mimetypes
import shutil
import tempfile
import uuid
from pathlib import Path

import httpx

from config import settings


def _local_url(rel: str) -> str:
    return f"{settings.public_base_url.rstrip('/')}/media/{rel}"


def _r2_client():
    import boto3  # optional dependency

    return boto3.client(
        "s3",
        endpoint_url=f"https://{settings.r2_account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=settings.r2_access_key_id,
        aws_secret_access_key=settings.r2_secret_access_key,
        region_name="auto",
    )


async def store_file(src: Path, folder: str, filename: str | None = None) -> str:
    """Persist a file and return its public URL."""
    name = filename or f"{uuid.uuid4().hex[:12]}{src.suffix.lower()}"
    rel = f"{folder.strip('/')}/{name}"

    if settings.r2_enabled:
        content_type = mimetypes.guess_type(name)[0] or "application/octet-stream"

        def _upload():
            _r2_client().upload_file(str(src), settings.r2_bucket, rel, ExtraArgs={"ContentType": content_type})

        await asyncio.to_thread(_upload)
        # keep a local copy too, so TikTok FILE_UPLOAD can read it without re-downloading
        local = settings.media_path / rel
        local.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(shutil.copyfile, src, local)
        return f"{settings.r2_public_url.rstrip('/')}/{rel}"

    dest = settings.media_path / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() != dest.resolve():
        await asyncio.to_thread(shutil.copyfile, src, dest)
    return _local_url(rel)


async def store_bytes(data: bytes, folder: str, suffix: str) -> str:
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)
    try:
        return await store_file(tmp_path, folder)
    finally:
        tmp_path.unlink(missing_ok=True)


async def cache_remote(url: str | None, folder: str, suffix: str = ".jpg") -> str | None:
    """Download a remote asset (e.g. an expiring TikTok cover URL) and store it. Returns original URL on failure."""
    if not url:
        return None
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
            r = await client.get(url)
            r.raise_for_status()
            return await store_bytes(r.content, folder, suffix)
    except Exception:
        return url


async def local_path_for(url: str) -> Path:
    """Resolve a stored media URL back to a local file, downloading it if needed."""
    for prefix in (f"{settings.public_base_url.rstrip('/')}/media/", f"{settings.r2_public_url.rstrip('/')}/" if settings.r2_public_url else None):
        if prefix and url.startswith(prefix):
            local = settings.media_path / url[len(prefix):]
            if local.exists():
                return local
    tmp = Path(tempfile.mkdtemp()) / (Path(url.split("?")[0]).name or "media.bin")
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
        r = await client.get(url)
        r.raise_for_status()
        tmp.write_bytes(r.content)
    return tmp


def is_publicly_reachable(url: str) -> bool:
    host = httpx.URL(url).host
    return host not in {"localhost", "127.0.0.1", "0.0.0.0"} and not host.endswith(".local")
