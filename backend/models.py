from datetime import datetime, timezone

from sqlalchemy import JSON, BigInteger, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SocialAccount(Base):
    __tablename__ = "social_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16), index=True)  # tiktok | instagram
    account_handle: Mapped[str | None] = mapped_column(String(255))
    access_token: Mapped[str | None] = mapped_column(Text)
    refresh_token: Mapped[str | None] = mapped_column(Text)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ViralBenchmark(Base):
    __tablename__ = "viral_benchmarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16), index=True)
    niche_tag: Mapped[str] = mapped_column(String(255), index=True)
    source_url: Mapped[str] = mapped_column(Text, unique=True)
    cover_url: Mapped[str | None] = mapped_column(Text)
    caption: Mapped[str | None] = mapped_column(Text)
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    audio_title: Mapped[str | None] = mapped_column(String(512))
    audio_id: Mapped[str | None] = mapped_column(String(255))
    views: Mapped[int] = mapped_column(BigInteger, default=0)
    likes: Mapped[int] = mapped_column(BigInteger, default=0)
    comments: Mapped[int] = mapped_column(BigInteger, default=0)
    shares: Mapped[int] = mapped_column(BigInteger, default=0)
    creator_followers: Mapped[int] = mapped_column(BigInteger, default=0)
    engagement_velocity: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    audit_json: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    # Extra (beyond core spec): direct media URL from the scraper, used by the auditor before yt-dlp
    video_url: Mapped[str | None] = mapped_column(Text)
    creator_handle: Mapped[str | None] = mapped_column(String(255))


class ContentQueue(Base):
    __tablename__ = "content_queue"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    benchmark_id: Mapped[int | None] = mapped_column(ForeignKey("viral_benchmarks.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(255), default="Untitled post")
    platform: Mapped[str] = mapped_column(String(16), default="both")  # tiktok | instagram | both
    post_type: Mapped[str] = mapped_column(String(16), default="video")  # video | carousel
    caption: Mapped[str | None] = mapped_column(Text)
    hashtags: Mapped[list] = mapped_column(JSON, default=list)
    recommended_song: Mapped[str | None] = mapped_column(String(512))
    # {"instagram": [url, ...], "tiktok": [url, ...]}
    media_urls: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="draft", index=True)  # draft | scheduled | published | failed
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    published_url: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    # Extra columns beyond the core spec
    # {"captions": [...], "hooks": [...], "bpm": int, "audio_reason": str}
    variations: Mapped[dict | None] = mapped_column(JSON)
    # {"instagram": "<media id>", "tiktok": "<publish id>"}
    platform_post_ids: Mapped[dict | None] = mapped_column(JSON)
    last_error: Mapped[str | None] = mapped_column(Text)

    analytics: Mapped[list["PostAnalytics"]] = relationship(back_populates="content", cascade="all, delete-orphan")


class PostAnalytics(Base):
    __tablename__ = "post_analytics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    content_id: Mapped[int] = mapped_column(ForeignKey("content_queue.id", ondelete="CASCADE"), index=True)
    views: Mapped[int] = mapped_column(BigInteger, default=0)
    likes: Mapped[int] = mapped_column(BigInteger, default=0)
    comments: Mapped[int] = mapped_column(BigInteger, default=0)
    shares: Mapped[int] = mapped_column(BigInteger, default=0)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    content: Mapped[ContentQueue] = relationship(back_populates="analytics")
