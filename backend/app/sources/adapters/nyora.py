import asyncio
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from functools import partial
from typing import TypeVar

from nyora import AsyncNyora
from nyora.errors import NyoraConnectionError, NyoraHTTPError, NyoraTimeoutError
from nyora.models import Manga, MangaChapter, MangaDetails, SearchPage, Source

from app.config import Settings
from app.logging import fallback_context, get_logger, request_id_context
from app.sources.adapter import SourceAdapter
from app.sources.adapters.utils import (
    decode_opaque,
    encode_opaque,
    epoch_datetime,
    image_headers,
    parse_error,
    text,
)
from app.sources.exceptions import (
    SourceError,
    SourceNotFound,
    SourceParseError,
    SourceRateLimited,
    SourceTimeout,
    SourceUnavailable,
)
from app.sources.rate_limit import TokenBucketLimiter
from app.sources.schemas import (
    Chapter,
    MangaDetail,
    MangaSummary,
    PageImage,
    Pagination,
    SearchResult,
    SourceHealth,
)

logger = get_logger(__name__)
T = TypeVar("T")


class NyoraAdapter(SourceAdapter):
    id = "nyora"
    name = "Nyora"
    supported_languages = frozenset({"id"})

    def __init__(
        self,
        base_url: str | None,
        upstream_allowlist: list[str],
        limiter: TokenBucketLimiter,
        settings: Settings,
        *,
        client: AsyncNyora | None = None,
        client_factory: Callable[[str], AsyncNyora] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/") if base_url else None
        self.upstream_allowlist = frozenset(upstream_allowlist)
        self.limiter = limiter
        self.settings = settings
        self.client = client
        self.client_factory = client_factory or (
            lambda url: AsyncNyora.attach(
                url,
                timeout=settings.http_timeout_seconds,
                retries=settings.http_max_retries,
            )
        )

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.upstream_allowlist)

    async def search(
        self, query: str, *, lang: str, page: int, limit: int
    ) -> SearchResult:
        client = self._get_client()
        sources = await self._call("/sources", client.sources.list)
        upstreams = [item for item in sources if self._allowed_source(item)]
        if not upstreams:
            return SearchResult(items=[], page=page, limit=limit)
        outcomes = await asyncio.gather(
            *(
                self._call(
                    "/sources/search",
                    partial(client.manga.search, upstream.id, query, page),
                )
                for upstream in upstreams
            ),
            return_exceptions=True,
        )
        errors = [item for item in outcomes if isinstance(item, SourceError)]
        successes = [item for item in outcomes if isinstance(item, SearchPage)]
        if not successes and errors:
            raise errors[0]
        items = [
            self._summary(upstream, manga)
            for upstream, outcome in zip(upstreams, outcomes, strict=True)
            if isinstance(outcome, SearchPage)
            for manga in outcome.entries
        ][:limit]
        has_next = any(item.has_next_page for item in successes)
        return SearchResult(
            items=items,
            page=page,
            limit=limit,
            has_next=has_next,
        )

    async def get_manga(
        self,
        manga_id: str,
        *,
        lang: str,
        chapter_page: int,
        chapter_limit: int,
        chapter_order: str,
    ) -> MangaDetail:
        identifier = self._decode(manga_id, frozenset({"upstream", "url", "manga_id"}))
        client = self._get_client()
        details = await self._call(
            "/manga/details",
            lambda: client.manga.details(
                identifier["upstream"],
                identifier["url"],
                manga_id=identifier.get("manga_id") or None,
            ),
        )
        summary = self._summary_from_details(identifier["upstream"], details, manga_id)
        chapters = [
            self._chapter(identifier["upstream"], manga_id, item)
            for item in details.chapters
        ]
        chapters.sort(
            key=lambda item: self._chapter_number(item.number),
            reverse=chapter_order == "desc",
        )
        start = (chapter_page - 1) * chapter_limit
        return MangaDetail(
            **summary.model_dump(),
            authors=details.manga.authors,
            chapters=chapters[start : start + chapter_limit],
            chapter_pagination=Pagination(
                page=chapter_page,
                limit=chapter_limit,
                total=len(chapters),
                has_next=start + chapter_limit < len(chapters),
            ),
        )

    async def get_pages(self, chapter_id: str, *, lang: str | None) -> list[PageImage]:
        identifier = self._decode(chapter_id, frozenset({"upstream", "url"}))
        client = self._get_client()
        pages = await self._call(
            "/manga/pages",
            lambda: client.manga.pages(
                identifier["upstream"],
                identifier["url"],
                branch=identifier.get("branch") or None,
            ),
        )
        return [
            PageImage(
                index=index,
                url=item.url,
                headers=image_headers(item.headers),
            )
            for index, item in enumerate(pages)
            if item.url
        ]

    async def healthcheck(self) -> SourceHealth:
        client = self._get_client()
        await self._call("/health", client.health)
        return SourceHealth(status="healthy", checked_at=datetime.now(UTC))

    async def close(self) -> None:
        if self.client is not None:
            await self.client.close()

    def _get_client(self) -> AsyncNyora:
        if not self.base_url:
            raise SourceUnavailable("NYORA_BASE_URL is not configured", source=self.id)
        if self.client is None:
            self.client = self.client_factory(self.base_url)
        return self.client

    async def _call(self, endpoint: str, operation: Callable[[], Awaitable[T]]) -> T:
        started = time.perf_counter()
        status = 0
        try:
            async with asyncio.timeout(self.settings.request_budget_seconds):
                await self.limiter.acquire(self.id, self.settings.nyora_rate_per_second)
                value = await operation()
                status = 200
                return value
        except TimeoutError as exc:
            raise SourceTimeout("Nyora request budget exhausted", source=self.id) from exc
        except NyoraTimeoutError as exc:
            status = 504
            raise SourceTimeout("Nyora request timed out", source=self.id) from exc
        except NyoraConnectionError as exc:
            raise SourceError("Could not connect to Nyora helper", source=self.id) from exc
        except NyoraHTTPError as exc:
            status = exc.status_code
            if exc.status_code == 404:
                raise SourceNotFound("Resource was not found by Nyora", source=self.id) from exc
            if exc.status_code == 429:
                raise SourceRateLimited("Nyora helper rate limit exceeded", source=self.id) from exc
            raise SourceError(
                f"Nyora helper returned HTTP {exc.status_code}", source=self.id
            ) from exc
        finally:
            logger.info(
                "outbound_request",
                source=self.id,
                endpoint=endpoint,
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
                status=status,
                fallback_used=fallback_context.get(),
                request_id=request_id_context.get(),
            )

    def _allowed_source(self, source: Source) -> bool:
        return source.id in self.upstream_allowlist and source.lang.lower().split("-")[0] == "id"

    def _summary(self, upstream: Source, manga: Manga) -> MangaSummary:
        manga_id = encode_opaque(
            {"upstream": upstream.id, "url": manga.url, "manga_id": manga.id, "title": manga.title}
        )
        return self._summary_from_manga(upstream.id, manga, manga_id)

    def _summary_from_details(
        self, upstream: str, details: MangaDetails, manga_id: str
    ) -> MangaSummary:
        return self._summary_from_manga(upstream, details.manga, manga_id)

    def _summary_from_manga(self, upstream: str, manga: Manga, manga_id: str) -> MangaSummary:
        if not manga.title:
            raise parse_error(self.id)
        tags = [
            text(item.get("name", item.get("title", item.get("id"))))
            for item in manga.tags
        ]
        return MangaSummary(
            id=manga_id,
            source=self.id,
            title=manga.title,
            alt_titles=manga.alt_titles,
            cover_url=manga.cover_url or manga.large_cover_url or None,
            status=manga.state or "unknown",
            tags=[item for item in tags if item],
            description=manga.description or None,
            original_language="id",
        )

    def _chapter(self, upstream: str, manga_id: str, chapter: MangaChapter) -> Chapter:
        chapter_id = encode_opaque(
            {"upstream": upstream, "url": chapter.url, "branch": chapter.branch or ""}
        )
        return Chapter(
            id=chapter_id,
            source=self.id,
            manga_id=manga_id,
            number=chapter.number,
            title=chapter.title or None,
            language="id",
            published_at=epoch_datetime(chapter.upload_date),
            page_count=len(chapter.pages) if chapter.pages else None,
        )

    def _decode(self, value: str, required: frozenset[str]) -> dict[str, str]:
        try:
            identifier = decode_opaque(value, required)
        except SourceParseError as exc:
            raise SourceNotFound("Invalid Nyora identifier", source=self.id) from exc
        if identifier["upstream"] not in self.upstream_allowlist:
            raise SourceNotFound("Nyora upstream is not allowed", source=self.id)
        return identifier

    @staticmethod
    def _chapter_number(value: float | None) -> float:
        return value if value is not None else -1.0
