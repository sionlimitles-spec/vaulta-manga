import asyncio

import pytest
from redis.asyncio import Redis

from app.config import Settings
from app.sources.cache import ResponseCache
from app.sources.exceptions import (
    SourceNotFound,
    SourceTimeout,
    SourceUnavailable,
    UnsupportedLanguage,
)
from app.sources.registry import SourceRegistry
from app.sources.service import SourceService
from tests.helpers import StubAdapter, search_result


def make_service(
    settings: Settings,
    redis: Redis,
    *adapters: StubAdapter,
    chain: str = "primary,secondary,tertiary",
) -> SourceService:
    configured = settings.model_copy(update={"fallback_chain": chain})
    return SourceService(
        SourceRegistry(list(adapters)), ResponseCache(redis), configured
    )


async def test_search_uses_primary_without_fallback(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary")
    secondary = StubAdapter("secondary")
    service = make_service(settings, fake_redis, primary, secondary)
    result = await service.search("primary", query="x", lang="id", page=1, limit=20)
    assert result.resolved_source == "primary"
    assert secondary.search_calls == 0
    assert result.data.items[0].source == "primary"


@pytest.mark.parametrize(
    "error",
    [SourceTimeout("timeout"), SourceUnavailable("down")],
)
async def test_retryable_primary_errors_fall_back(
    error: Exception, settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary", search_behavior=error)
    secondary = StubAdapter("secondary")
    service = make_service(settings, fake_redis, primary, secondary)
    result = await service.search("primary", query="x", lang="id", page=1, limit=20)
    assert result.resolved_source == "secondary"
    assert secondary.search_calls == 1
    assert result.attempts[-2].outcome == "error"


async def test_empty_search_falls_back_and_records_attempts(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary", search_behavior=search_result("primary", empty=True))
    secondary = StubAdapter("secondary")
    service = make_service(settings, fake_redis, primary, secondary)
    result = await service.search("primary", query="x", lang="id", page=1, limit=20)
    assert result.resolved_source == "secondary"
    assert [item.outcome for item in result.attempts] == ["empty", "success"]


async def test_all_empty_results_identify_last_resolved_source(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary", search_behavior=search_result("primary", empty=True))
    secondary = StubAdapter("secondary", search_behavior=search_result("secondary", empty=True))
    service = make_service(settings, fake_redis, primary, secondary, chain="primary,secondary")
    result = await service.search("primary", query="x", lang="id", page=1, limit=20)
    assert result.resolved_source == "secondary"
    assert result.data.items == []


async def test_unsupported_language_is_skipped_during_search(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary", languages=frozenset({"id"}))
    secondary = StubAdapter("secondary", languages=frozenset({"en"}))
    service = make_service(settings, fake_redis, primary, secondary)
    result = await service.search("primary", query="x", lang="en", page=1, limit=20)
    assert primary.search_calls == 0
    assert result.resolved_source == "secondary"
    assert result.attempts[0].outcome == "skipped"


async def test_no_language_support_returns_422(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary", languages=frozenset({"id"}))
    service = make_service(settings, fake_redis, primary, chain="primary")
    with pytest.raises(UnsupportedLanguage):
        await service.search("primary", query="x", lang="fr", page=1, limit=20)


async def test_not_found_does_not_fall_back(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary", search_behavior=SourceNotFound("missing"))
    secondary = StubAdapter("secondary")
    service = make_service(settings, fake_redis, primary, secondary)
    with pytest.raises(SourceNotFound) as caught:
        await service.search("primary", query="x", lang="id", page=1, limit=20)
    assert secondary.search_calls == 0
    assert caught.value.context["fallback_used"] is False


async def test_detail_and_pages_never_fall_back(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter(
        "primary",
        detail_behavior=SourceTimeout("detail timeout"),
        pages_behavior=SourceTimeout("pages timeout"),
    )
    secondary = StubAdapter("secondary")
    service = make_service(settings, fake_redis, primary, secondary)
    with pytest.raises(SourceTimeout):
        await service.get_manga(
            "primary",
            "manga-1",
            lang="id",
            chapter_page=1,
            chapter_limit=100,
            chapter_order="asc",
        )
    with pytest.raises(SourceTimeout):
        await service.get_pages("primary", "chapter-1", lang="id")
    assert secondary.detail_calls == 0
    assert secondary.pages_calls == 0


async def test_success_and_upstream_error_are_cached(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary")
    service = make_service(settings, fake_redis, primary, chain="primary")
    first = await service.search("primary", query="x", lang="id", page=1, limit=20)
    second = await service.search("primary", query="x", lang="id", page=1, limit=20)
    assert first.cached is False
    assert second.cached is True
    assert primary.search_calls == 1

    failing = StubAdapter("failing", search_behavior=SourceTimeout("timeout"))
    failing_service = make_service(settings, fake_redis, failing, chain="failing")
    for _ in range(2):
        with pytest.raises(SourceTimeout):
            await failing_service.search("failing", query="x", lang="id", page=1, limit=20)
    assert failing.search_calls == 1


async def test_unconfigured_direct_detail_is_503(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary", configured=False)
    service = make_service(settings, fake_redis, primary, chain="primary")
    with pytest.raises(SourceUnavailable):
        await service.get_manga(
            "primary",
            "manga-1",
            lang="id",
            chapter_page=1,
            chapter_limit=100,
            chapter_order="asc",
        )


async def test_resolve_page_uses_server_side_index(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary")
    service = make_service(settings, fake_redis, primary, chain="primary")
    assert (await service.resolve_page("primary", "chapter-1", 1, lang="id")).index == 1
    with pytest.raises(SourceNotFound):
        await service.resolve_page("primary", "chapter-1", 9, lang="id")


async def test_health_probes_concurrently_and_populates_list_cache(
    settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary", health_delay=0.05)
    secondary = StubAdapter("secondary", health_delay=0.05)
    service = make_service(settings, fake_redis, primary, secondary)
    loop = asyncio.get_running_loop()
    started = loop.time()
    health = await service.probe_health()
    elapsed = loop.time() - started
    assert elapsed < 0.09
    assert health.status == "healthy"
    assert all(item.health and item.health.latency_ms is not None for item in health.sources)
    infos = await service.list_sources()
    assert all(item.health is not None for item in infos)
