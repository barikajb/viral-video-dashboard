"""Central settings, loaded from environment variables / .env."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Core
    database_url: str = "sqlite+aiosqlite:///./dev.db"
    media_dir: str = "./media"
    public_base_url: str = "http://localhost:8000"  # public URL of this API (Instagram must fetch media from it)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_origin_regex: str = r"https://.*\.pages\.dev"
    frontend_url: str = "http://localhost:5173"
    enable_scheduler: bool = True

    # Discovery
    apify_api_token: str = ""
    apify_tiktok_actor: str = "clockworks/tiktok-scraper"
    apify_instagram_actor: str = "apify/instagram-hashtag-scraper"
    scan_results_per_query: int = 40
    scan_keep_top: int = 10
    scan_audit_top: int = 4

    # AI
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    groq_api_key: str = ""
    groq_text_model: str = "llama-3.3-70b-versatile"
    groq_whisper_model: str = "whisper-large-v3-turbo"
    tts_voice: str = "en-US-AndrewNeural"

    # Instagram Graph API
    instagram_access_token: str = ""
    instagram_account_id: str = ""
    instagram_graph_host: str = "graph.facebook.com"  # or graph.instagram.com for "Instagram Login" tokens
    instagram_graph_version: str = "v23.0"

    # TikTok
    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    tiktok_redirect_uri: str = "http://localhost:8000/api/auth/tiktok/callback"

    # Optional Cloudflare R2 (S3-compatible) storage for rendered media
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    r2_public_url: str = ""  # e.g. https://pub-xxxx.r2.dev

    @property
    def async_database_url(self) -> str:
        url = self.database_url
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://"):]
        return url

    @property
    def media_path(self) -> Path:
        p = Path(self.media_dir).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def r2_enabled(self) -> bool:
        return all([self.r2_account_id, self.r2_access_key_id, self.r2_secret_access_key, self.r2_bucket, self.r2_public_url])


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
