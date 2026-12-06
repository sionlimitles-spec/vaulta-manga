from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field


class Schema(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


class Pagination(Schema):
    page: int = Field(ge=1)
    limit: int = Field(ge=1)
    total: int | None = Field(default=None, ge=0)
    has_next: bool = False


class MangaSummary(Schema):
    id: str
    source: str
    title: str
    alt_titles: list[str] = Field(default_factory=list)
    cover_url: str | None = None
    status: str = "unknown"
    tags: list[str] = Field(default_factory=list)
    description: str | None = None
    original_language: str | None = None


class Chapter(Schema):
    id: str
    source: str
    manga_id: str
    number: float | None = None
    title: str | None = None
    language: str
    published_at: datetime | None = None
    page_count: int | None = Field(default=None, ge=0)


class MangaDetail(MangaSummary):
    chapters: list[Chapter] = Field(default_factory=list)
    chapter_pagination: Pagination
    authors: list[str] = Field(default_factory=list)


class SearchResult(Schema):
    items: list[MangaSummary] = Field(default_factory=list)
    page: int = Field(ge=1)
    limit: int = Field(ge=1)
    total: int | None = Field(default=None, ge=0)
    has_next: bool = False


class PageImage(Schema):
    index: int = Field(ge=0)
    url: str
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    headers: dict[str, str] = Field(default_factory=dict)


class SourceHealth(Schema):
    status: Literal["healthy", "degraded", "down"]
    latency_ms: float | None = Field(default=None, ge=0)
    checked_at: datetime
    reason: str | None = None


class Attribution(Schema):
    text: str
    url: str


class SourceInfo(Schema):
    id: str
    name: str
    languages: list[str]
    experimental: bool = False
    enabled: bool
    attribution: Attribution | None = None
    health: SourceHealth | None = None


class SourcesHealth(Schema):
    status: Literal["healthy", "degraded", "down"]
    sources: list[SourceInfo]
    checked_at: datetime


class SourceAttempt(Schema):
    source: str
    outcome: str
    detail: str | None = None


class ResponseMeta(Schema):
    request_id: str
    requested_source: str | None = None
    resolved_source: str | None = None
    attempts: list[SourceAttempt] = Field(default_factory=list)
    fallback_used: bool = False
    cache_hit: bool = False


DataT = TypeVar("DataT")


class ApiEnvelope(Schema, Generic[DataT]):
    data: DataT
    meta: ResponseMeta


class ProblemDetails(Schema):
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str
    code: str
    request_id: str
    attempts: list[SourceAttempt] = Field(default_factory=list)
    fallback_used: bool = False
