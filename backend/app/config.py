from functools import lru_cache
from urllib.parse import urlsplit

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Vaulta Sources API"
    environment: str = "development"
    redis_url: str = "redis://127.0.0.1:6379/0"
    mangadex_base_url: str = "https://api.mangadex.org"
    nyora_base_url: str | None = None
    nyora_upstream_allowlist: str = "komiku,westmanga"
    consumet_base_url: str | None = None
    consumet_provider_allowlist: str = "mangapill,mangahere,asurascans"
    komiku_base_url: str = "https://komiku.org"
    westmanga_base_url: str = ""
    fallback_chain: str = "mangadex,nyora,consumet,komiku,westmanga"
    cors_origins: str = "http://localhost:3000,http://localhost:5173"
    nvidia_api_key: str = ""

    @field_validator(
        "mangadex_base_url",
        "nyora_base_url",
        "consumet_base_url",
        "komiku_base_url",
        "westmanga_base_url",
    )
    @classmethod
    def _validate_source_url(cls, value: str | None) -> str | None:
        if not value:
            return value
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"}:
            raise ValueError("Source URL must use http or https")
        if parts.username or parts.password:
            raise ValueError("Source URL must not embed credentials")
        if not parts.hostname:
            raise ValueError("Source URL must include a host")
        return value

    cache_search_ttl: int = Field(default=300, ge=1, le=86400)
    cache_detail_ttl: int = Field(default=600, ge=1, le=86400)
    cache_pages_ttl: int = Field(default=60, ge=1, le=3600)
    cache_health_ttl: int = Field(default=15, ge=1, le=300)
    cache_error_ttl: int = Field(default=5, ge=1, le=60)
    mangadex_rate_per_second: float = Field(default=5.0, gt=0, le=5)
    nyora_rate_per_second: float = Field(default=2.0, gt=0, le=10)
    consumet_rate_per_second: float = Field(default=1.0, gt=0, le=10)
    local_rate_per_second: float = Field(default=0.5, gt=0, le=10)
    http_timeout_seconds: float = Field(default=8.0, gt=0, le=60)
    request_budget_seconds: float = Field(default=20.0, gt=0, le=120)
    http_max_retries: int = Field(default=2, ge=0, le=3)
    retry_backoff_seconds: float = Field(default=0.25, ge=0, le=5)
    max_retry_after_seconds: float = Field(default=2.0, ge=0, le=30)
    image_max_bytes: int = Field(default=10_000_000, ge=1024, le=50_000_000)
    image_timeout_seconds: float = Field(default=10.0, gt=0, le=60)

    # Nano Recap
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    elevenlabs_base_url: str = "https://api.elevenlabs.io/v1"
    blob_read_write_token: str = ""
    blob_api_url: str = "https://blob.vercel-storage.com"
    recap_sandbox_snapshot: str = ""
    recap_worker_token: str = ""
    recap_database_url: str = Field(
        default="",
        validation_alias=AliasChoices("RECAP_DATABASE_URL", "DATABASE_URL"),
    )
    recap_max_pages: int = Field(default=40, ge=1, le=60)
    recap_max_crops_per_page: int = Field(default=4, ge=1, le=8)
    recap_max_panels: int = Field(default=120, ge=1, le=200)
    recap_max_segments: int = Field(default=120, ge=1, le=200)
    recap_video_width: int = Field(default=1080, ge=360, le=2160)
    recap_video_height: int = Field(default=1920, ge=640, le=3840)
    recap_sandbox_timeout_seconds: int = Field(default=3600, ge=300, le=14400)
    recap_gemini_timeout_seconds: float = Field(default=120.0, gt=0, le=300)

    @field_validator(
        "mangadex_base_url",
        "nyora_base_url",
        "consumet_base_url",
        "komiku_base_url",
        "westmanga_base_url",
    )
    @classmethod
    def validate_source_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return value
        candidate = value.strip()
        parsed = urlsplit(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Source URL must use HTTP or HTTPS and include a host")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("Source URL must not contain credentials")
        if parsed.query or parsed.fragment:
            raise ValueError("Source URL must not contain a query or fragment")
        return candidate.rstrip("/")

    @property
    def fallback_sources(self) -> list[str]:
        return split_csv(self.fallback_chain)

    @property
    def consumet_providers(self) -> list[str]:
        allowed = {"mangapill", "mangahere", "asurascans"}
        return [item for item in split_csv(self.consumet_provider_allowlist) if item in allowed]

    @property
    def nyora_upstreams(self) -> list[str]:
        return split_csv(self.nyora_upstream_allowlist)

    @property
    def cors_origin_list(self) -> list[str]:
        return split_csv(self.cors_origins)


def split_csv(value: str) -> list[str]:
    return list(dict.fromkeys(item.strip().lower() for item in value.split(",") if item.strip()))


@lru_cache
def get_settings() -> Settings:
    return Settings()
