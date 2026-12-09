import shutil
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models import ContentQueue
from schemas import QueueOut
from services.generator import generate_content_from_blueprint
from services.media_tools import IMAGE_EXTS, VIDEO_EXTS

router = APIRouter(prefix="/api/studio", tags=["studio"])

MAX_FILES = 20
MAX_FILE_BYTES = 300 * 1024 * 1024


@router.post("/generate", response_model=QueueOut)
async def generate(
    files: list[UploadFile] = File(..., description="Raw job-site photos and/or clips"),
    post_type: Literal["video", "carousel"] = Form("video"),
    platform: Literal["tiktok", "instagram", "both"] = Form("both"),
    topic_notes: str = Form(""),
    benchmark_id: int | None = Form(None),
    voiceover: bool = Form(False),
    db: AsyncSession = Depends(get_db),
):
    if not files:
        raise HTTPException(400, "Upload at least one file")
    if len(files) > MAX_FILES:
        raise HTTPException(400, f"Max {MAX_FILES} files")

    work = Path(tempfile.mkdtemp(prefix="upload_"))
    try:
        paths: list[str] = []
        for i, f in enumerate(files):
            ext = Path(f.filename or "").suffix.lower()
            if ext not in VIDEO_EXTS | IMAGE_EXTS:
                raise HTTPException(400, f"Unsupported file type: {f.filename}")
            dest = work / f"in_{i:02d}{ext}"
            size = 0
            with dest.open("wb") as out:
                while chunk := await f.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_FILE_BYTES:
                        raise HTTPException(413, f"{f.filename} is too large")
                    out.write(chunk)
            paths.append(str(dest))

        try:
            content_id = await generate_content_from_blueprint(
                benchmark_id, paths, topic_notes, post_type=post_type, platform=platform, voiceover=voiceover
            )
        except ValueError as e:
            raise HTTPException(400, str(e))
        except Exception as e:
            raise HTTPException(502, f"Generation failed: {e}")
        return await db.get(ContentQueue, content_id)
    finally:
        shutil.rmtree(work, ignore_errors=True)
