from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Platform = Literal["tiktok", "instagram"]
ScanPlatform = Literal["tiktok", "instagram", "both"]
PostType = Literal["video", "carousel"]
Status = Literal["draft", "scheduled", "published", "failed"]


# ---------- AI structured outputs ----------
class ViralBlueprint(BaseModel):
    visual_hook: str = Field(description="What happens on screen in the first 0-3 seconds and why it stops the scroll")
    wording_formula: str = Field(description="The reusable text/spoken hook formula, with placeholders, e.g. 'POV: you [pain] until [result]'")
    hashtag_mix: list[str] = Field(description="Recommended hashtag set modelled on the post: broad + niche + micro tags, each starting with #")
    audio_pattern: str = Field(description="Audio type, energy, BPM feel, where the beat drop/cut lands, voiceover or trending sound")
    replication_steps: list[str] = Field(description="Concrete shot-by-shot steps to recreate this format with your own footage")


class GeneratedCopy(BaseModel):
    title: str
    hooks: list[str] = Field(description="3 exact on-screen hook lines, max ~8 words each")
    captions: list[str] = Field(description="3 caption variations")
    hashtags: list[str]
    recommended_song: str
    audio_reason: str
    bpm: int = 120
    voiceover_script: str = ""
    slide_texts: list[str] = Field(default_factory=list, description="Short text for carousel slides after the hook slide")


# ---------- API ----------
class ScanRequest(BaseModel):
    niche_tag: str = Field(min_length=1)
    platform: ScanPlatform = "tiktok"
    audit_top: int | None = Field(default=None, ge=0, le=10)


class ScanJob(BaseModel):
    job_id: str
    status: Literal["queued", "running", "done", "error"]
    message: str = ""
    benchmark_ids: list[int] = []
    audited_ids: list[int] = []
    started_at: datetime
    finished_at: datetime | None = None


class BenchmarkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    platform: str
    niche_tag: str
    source_url: str
    cover_url: str | None
    caption: str | None
    hashtags: list | None
    audio_title: str | None
    audio_id: str | None
    views: int
    likes: int
    comments: int
    shares: int
    creator_followers: int
    engagement_velocity: float
    audit_json: dict | None
    created_at: datetime


class QueueOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    benchmark_id: int | None
    title: str
    platform: str
    post_type: str
    caption: str | None
    hashtags: list | None
    recommended_song: str | None
    media_urls: dict | None
    status: str
    scheduled_at: datetime | None
    published_url: str | None
    created_at: datetime
    variations: dict | None
    platform_post_ids: dict | None
    last_error: str | None


class QueuePatch(BaseModel):
    title: str | None = None
    caption: str | None = None
    hashtags: list[str] | None = None
    platform: ScanPlatform | None = None
    scheduled_at: datetime | None = None
    status: Status | None = None


class PublishRequest(BaseModel):
    target: Literal["instagram", "tiktok", "auto"] = "auto"


class AnalyticsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    content_id: int
    views: int
    likes: int
    comments: int
    shares: int
    synced_at: datetime
