import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from typing import Any, Generic, TypeVar, cast

from pydantic import BaseModel, TypeAdapter

from app.config import Settings
from app.logging import fallback_context, get_logger, request_id_context
from app.sources.adapter import SourceAdapter
from app.sources.cache import ResponseCache, cache_key
from app.sources.exceptions import (
    SourceError,
    SourceNotFound,
    SourceUnavailable,
    UnsupportedLanguage,
)
from app.sources.fallback import FallbackPolicy
from app.sources.registry import SourceRegistry
from app.sources.schemas import (
    MangaDetail,
    PageImage,
    SearchResult,
    SourceAttempt,
    SourceHealth,
    SourceInfo,
    SourcesHealth,
)

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel | list[PageImage])


@dataclass
class OperationResult(Generic[T]):
    data: T
    requested_source: str | None
    resolved_source: str | None
    attempts: list[SourceAttempt]
    cached: bool = False


class SourceService:
    def __init__(
        self,
        registry: SourceRegistry,
        cache: ResponseCache,
        settings: Settings,
    ) -> None:
        self.registry = registry
        self.cache = cache
        self.settings = settings
        self.fallback = FallbackPolicy(settings.fallback_sources)

    async def search(
        self, source_id: str, *, query: str, lang: str, page: int, limit: int
    ) -> OperationResult[SearchResult]:
        candidates = self.fallback.candidates(self.registry, source_id)
        supported = [item for item in candidates if lang in item.supported_languages]
        if not supported:
            raise UnsupportedLanguage(
                f"No fallback source supports language: {lang}", source=source_id
            )
        attempts = [
            SourceAttempt(source=item.id, outcome="skipped", detail="Language not supported")
            for item in candidates
            if item not in supported
        ]
        last_empty: SearchResult | None = None
        last_empty_source: str | None = None
        last_error: SourceError | None = None
        for adapter in supported:
            fallback_context.set(adapter.id != source_id)
            params = {"q": query, "lang": lang, "page": page, "limit": limit}
            try:
                result, cached = await self._run_cached(
                    adapter,
                    "search",
                    params,
                    self.settings.cache_search_ttl,
                    partial(adapter.search, query, lang=lang, page=page, limit=limit),
                    SearchResult.model_validate,
                )
            except SourceError as exc:
                attempts.append(
                    SourceAttempt(source=adapter.id, outcome="error", detail=exc.code)
                )
                if not self.fallback.should_fallback(exc):
                    self._set_error_context(exc, source_id, attempts)
                    raise
                last_error = exc
                continue
            if not result.items:
                attempts.append(SourceAttempt(source=adapter.id, outcome="empty"))
                last_empty = result
                last_empty_source = adapter.id
                continue
            attempts.append(SourceAttempt(source=adapter.id, outcome="success"))
            fallback_used = adapter.id != source_id
            fallback_context.set(fallback_used)
            self._log_operation(source_id, adapter.id, attempts, fallback_used)
            return OperationResult(result, source_id, adapter.id, attempts, cached)
        if last_empty is not None and last_empty_source is not None:
            fallback_used = last_empty_source != source_id
            fallback_context.set(fallback_used)
            self._log_operation(source_id, last_empty_source, attempts, fallback_used)
            return OperationResult(last_empty, source_id, last_empty_source, attempts)
        error = last_error or SourceUnavailable(
            "No source could complete the search", source=source_id
        )
        self._set_error_context(error, source_id, attempts)
        raise error

    async def get_manga(
        self,
        source_id: str,
        manga_id: str,
        *,
        lang: str,
        chapter_page: int,
        chapter_limit: int,
        chapter_order: str,
    ) -> OperationResult[MangaDetail]:
        adapter = self.registry.get(source_id)
        self._require_language(adapter, lang)
        params = {
            "manga_id": manga_id,
            "lang": lang,
            "chapter_page": chapter_page,
            "chapter_limit": chapter_limit,
            "chapter_order": chapter_order,
        }
        try:
            result, cached = await self._run_cached(
                adapter,
                "detail",
                params,
                self.settings.cache_detail_ttl,
                lambda: adapter.get_manga(
                    manga_id,
                    lang=lang,
                    chapter_page=chapter_page,
                    chapter_limit=chapter_limit,
                    chapter_order=chapter_order,
                ),
                MangaDetail.model_validate,
            )
        except SourceError as exc:
            self._set_single_error_context(exc, source_id)
            raise
        attempts = [SourceAttempt(source=source_id, outcome="success")]
        self._log_operation(source_id, source_id, attempts, False)
        return OperationResult(result, source_id, source_id, attempts, cached)

    async def get_pages(
        self, source_id: str, chapter_id: str, *, lang: str | None
    ) -> OperationResult[list[PageImage]]:
        adapter = self.registry.get(source_id)
        if lang is not None:
            self._require_language(adapter, lang)
        params = {"chapter_id": chapter_id, "lang": lang}
        try:
            result, cached = await self._run_cached(
                adapter,
                "pages",
                params,
                self.settings.cache_pages_ttl,
                lambda: adapter.get_pages(chapter_id, lang=lang),
                TypeAdapter(list[PageImage]).validate_python,
            )
        except SourceError as exc:
            self._set_single_error_context(exc, source_id)
            raise
        attempts = [SourceAttempt(source=source_id, outcome="success")]
        self._log_operation(source_id, source_id, attempts, False)
        return OperationResult(result, source_id, source_id, attempts, cached)

    async def resolve_page(
        self, source_id: str, chapter_id: str, index: int, *, lang: str | None
    ) -> PageImage:
        result = await self.get_pages(source_id, chapter_id, lang=lang)
        page = next((item for item in result.data if item.index == index), None)
        if page is None:
            raise SourceNotFound("Page index was not found", source=source_id)
        return page

    async def list_sources(self) -> list[SourceInfo]:
        infos: list[SourceInfo] = []
        for adapter in self.registry:
            key = cache_key(adapter.id, "health", {})
            cached = await self.cache.get(key)
            health = None
            if cached and cached.get("ok") is True:
                try:
                    health = SourceHealth.model_validate(cached.get("value"))
                except (ValueError, TypeError):
                    logger.warning("health_cache_payload_invalid", source=adapter.id)
            infos.append(adapter.info(health))
        return infos

    async def probe_health(self) -> SourcesHealth:
        pairs = await asyncio.gather(*(self._probe(adapter) for adapter in self.registry))
        infos = [adapter.info(health) for adapter, health in pairs]
        statuses = [item.health.status for item in infos if item.health is not None]
        if statuses and all(item == "healthy" for item in statuses):
            status = "healthy"
        elif statuses and all(item == "down" for item in statuses):
            status = "down"
        else:
            status = "degraded"
        checked_at = max(
            (item.health.checked_at for item in infos if item.health is not None),
            default=datetime.now(UTC),
        )
        return SourcesHealth(status=status, sources=infos, checked_at=checked_at)

    async def _probe(self, adapter: SourceAdapter) -> tuple[SourceAdapter, SourceHealth]:
        started = time.perf_counter()
        if not adapter.configured:
            health = SourceHealth(
                status="down",
                reason="Source URL is not configured",
                latency_ms=0,
                checked_at=datetime.now(UTC),
            )
        else:
            try:
                health = await adapter.healthcheck()
                if health.latency_ms is None:
                    health = health.model_copy(
                        update={
                            "latency_ms": round((time.perf_counter() - started) * 1000, 2)
                        }
                    )
            except SourceError as exc:
                health = SourceHealth(
                    status="down",
                    reason=exc.code,
                    latency_ms=round((time.perf_counter() - started) * 1000, 2),
                    checked_at=datetime.now(UTC),
                )
            except Exception as exc:
                logger.warning(
                    "health_probe_failed", source=adapter.id, error_type=type(exc).__name__
                )
                health = SourceHealth(
                    status="down",
                    reason="healthcheck_error",
                    latency_ms=round((time.perf_counter() - started) * 1000, 2),
                    checked_at=datetime.now(UTC),
                )
        key = cache_key(adapter.id, "health", {})
        await self.cache.set(
            key,
            {"ok": True, "value": health.model_dump(mode="json")},
            self.settings.cache_health_ttl,
        )
        return adapter, health

    async def _run_cached(
        self,
        adapter: SourceAdapter,
        operation: str,
        params: dict[str, Any],
        ttl: int,
        loader: Callable[[], Awaitable[T]],
        decoder: Callable[[Any], T],
    ) -> tuple[T, bool]:
        if not adapter.configured:
            raise SourceUnavailable("Source URL is not configured", source=adapter.id)
        key = cache_key(adapter.id, operation, params)
        cached = await self.cache.get(key)
        if cached is not None:
            if cached.get("ok") is True:
                try:
                    return decoder(cached.get("value")), True
                except (ValueError, TypeError):
                    logger.warning(
                        "cache_payload_invalid", source=adapter.id, operation=operation
                    )
            elif isinstance(cached.get("error"), dict):
                raise SourceError.from_cache(cast(dict[str, Any], cached["error"]))
        try:
            value = await loader()
        except SourceError as exc:
            exc.source = exc.source or adapter.id
            await self.cache.set(
                key,
                {"ok": False, "error": exc.cache_dump()},
                self.settings.cache_error_ttl,
            )
            raise
        if isinstance(value, BaseModel):
            serialized = value.model_dump(mode="json")
        else:
            serialized = TypeAdapter(list[PageImage]).dump_python(value, mode="json")
        await self.cache.set(key, {"ok": True, "value": serialized}, ttl)
        return value, False

    @staticmethod
    def _require_language(adapter: SourceAdapter, lang: str) -> None:
        if lang not in adapter.supported_languages:
            raise UnsupportedLanguage(
                f"Source {adapter.id} does not support language: {lang}", source=adapter.id
            )

    def _set_error_context(
        self, error: SourceError, requested: str, attempts: list[SourceAttempt]
    ) -> None:
        fallback_used = any(
            item.source != requested and item.outcome != "skipped" for item in attempts
        )
        fallback_context.set(fallback_used)
        error.context.update(
            {
                "requested_source": requested,
                "attempts": [item.model_dump(mode="json") for item in attempts],
                "fallback_used": fallback_used,
            }
        )
        self._log_operation(requested, error.source, attempts, fallback_used)

    def _set_single_error_context(self, error: SourceError, source_id: str) -> None:
        attempts = [SourceAttempt(source=source_id, outcome="error", detail=error.code)]
        fallback_context.set(False)
        error.context.update(
            {
                "requested_source": source_id,
                "attempts": [item.model_dump(mode="json") for item in attempts],
                "fallback_used": False,
            }
        )
        self._log_operation(source_id, source_id, attempts, False)

    @staticmethod
    def _log_operation(
        requested: str,
        resolved: str | None,
        attempts: list[SourceAttempt],
        fallback_used: bool,
    ) -> None:
        logger.info(
            "source_operation",
            source=resolved,
            requested_source=requested,
            resolved_source=resolved,
            attempts=[item.model_dump(mode="json") for item in attempts],
            fallback_used=fallback_used,
            request_id=request_id_context.get(),
        )
