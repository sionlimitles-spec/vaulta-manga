from collections.abc import AsyncIterator

import httpx
import pytest
from openapi_spec_validator import validate
from redis.asyncio import Redis
from structlog.testing import capture_logs

from app.config import Settings
from app.main import create_app
from app.sources.cache import ResponseCache
from app.sources.exceptions import SourceError, SourceTimeout, SourceUnavailable
from app.sources.registry import SourceRegistry
from app.sources.schemas import Attribution
from app.sources.service import SourceService
from tests.helpers import StubAdapter


def build_api(
    settings: Settings,
    redis: Redis,
    *adapters: StubAdapter,
    chain: str = "primary,secondary",
) -> tuple[httpx.AsyncClient, SourceService]:
    app = create_app(settings, redis_client=redis)
    service = SourceService(
        SourceRegistry(list(adapters)),
        ResponseCache(redis),
        settings.model_copy(update={"fallback_chain": chain}),
    )
    app.state.service = service
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://testserver"), service


@pytest.fixture
async def client(
    settings: Settings, fake_redis: Redis
) -> AsyncIterator[tuple[httpx.AsyncClient, StubAdapter, StubAdapter]]:
    primary = StubAdapter("primary")
    primary.attribution = Attribution(text="Fixture credit", url="https://source.test")
    secondary = StubAdapter("secondary")
    api, _ = build_api(settings, fake_redis, primary, secondary)
    async with api:
        yield api, primary, secondary


async def test_sources_contract(
    client: tuple[httpx.AsyncClient, StubAdapter, StubAdapter],
) -> None:
    api, _, _ = client
    response = await api.get("/sources")
    assert response.status_code == 200
    payload = response.json()
    assert set(payload) == {"data", "meta"}
    source = payload["data"][0]
    assert set(source) == {
        "id",
        "name",
        "languages",
        "experimental",
        "enabled",
        "attribution",
        "health",
    }
    assert source["attribution"] == {
        "text": "Fixture credit",
        "url": "https://source.test",
    }
    assert source["health"] is None


async def test_health_contract_and_unconfigured_reason(
    settings: Settings, fake_redis: Redis
) -> None:
    api, _ = build_api(
        settings,
        fake_redis,
        StubAdapter("primary"),
        StubAdapter("secondary", configured=False),
    )
    async with api:
        response = await api.get("/sources/health")
    assert response.status_code == 200
    data = response.json()["data"]
    assert set(data) == {"status", "sources", "checked_at"}
    assert data["status"] == "degraded"
    assert data["sources"][0]["health"]["status"] == "healthy"
    assert data["sources"][0]["health"]["latency_ms"] >= 0
    assert data["sources"][1]["enabled"] is False
    assert data["sources"][1]["health"]["status"] == "down"
    assert data["sources"][1]["health"]["reason"]


async def test_search_contract(
    client: tuple[httpx.AsyncClient, StubAdapter, StubAdapter],
) -> None:
    api, _, _ = client
    response = await api.get("/sources/primary/search", params={"q": "fixture"})
    payload = response.json()
    assert response.status_code == 200
    assert set(payload["data"]) == {"items", "page", "limit", "total", "has_next"}
    assert payload["data"]["page"] == 1
    assert payload["data"]["limit"] == 20
    assert payload["meta"]["requested_source"] == "primary"
    assert payload["meta"]["resolved_source"] == "primary"
    assert payload["meta"]["fallback_used"] is False
    assert "cache_hit" in payload["meta"]


async def test_search_fallback_metadata(settings: Settings, fake_redis: Redis) -> None:
    primary = StubAdapter("primary", search_behavior=SourceTimeout("timeout"))
    secondary = StubAdapter("secondary")
    api, _ = build_api(settings, fake_redis, primary, secondary)
    async with api:
        response = await api.get("/sources/primary/search", params={"q": "fixture"})
    payload = response.json()
    assert response.status_code == 200
    assert payload["meta"]["resolved_source"] == "secondary"
    assert payload["meta"]["fallback_used"] is True
    assert [item["outcome"] for item in payload["meta"]["attempts"]] == [
        "error",
        "success",
    ]


async def test_detail_and_pages_contract(
    client: tuple[httpx.AsyncClient, StubAdapter, StubAdapter],
) -> None:
    api, _, _ = client
    detail_response = await api.get("/sources/primary/manga/manga-1")
    detail = detail_response.json()["data"]
    assert detail_response.status_code == 200
    assert "chapter_pagination" in detail
    assert "pagination" not in detail
    assert detail["chapters"][0]["id"] == "chapter-1"
    pages_response = await api.get("/sources/primary/chapters/chapter-1/pages")
    pages = pages_response.json()["data"]
    assert pages_response.status_code == 200
    assert isinstance(pages, list)
    assert pages[0]["index"] == 0


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (SourceError("bad upstream"), 502),
        (SourceUnavailable("not configured"), 503),
        (SourceTimeout("timeout"), 504),
    ],
)
async def test_structured_upstream_errors(
    error: Exception, status: int, settings: Settings, fake_redis: Redis
) -> None:
    primary = StubAdapter("primary", search_behavior=error)
    api, _ = build_api(settings, fake_redis, primary, chain="primary")
    async with api:
        response = await api.get("/sources/primary/search", params={"q": "fixture"})
    assert response.status_code == status
    assert response.headers["content-type"].startswith("application/problem+json")
    problem = response.json()
    assert problem["status"] == status
    assert problem["request_id"]
    assert "stack" not in response.text.lower()


async def test_unknown_source_and_validation_are_problem_json(
    client: tuple[httpx.AsyncClient, StubAdapter, StubAdapter],
) -> None:
    api, _, _ = client
    unknown = await api.get("/sources/missing/search", params={"q": "x"})
    invalid = await api.get("/sources/primary/search", params={"q": "x", "limit": 0})
    too_long = await api.get("/sources/primary/search", params={"q": "x" * 121})
    assert unknown.status_code == 404
    assert invalid.status_code == 422
    assert too_long.status_code == 422
    assert invalid.headers["content-type"].startswith("application/problem+json")
    assert invalid.json()["code"] == "validation_error"


async def test_openapi_and_documentation_endpoints(
    client: tuple[httpx.AsyncClient, StubAdapter, StubAdapter],
) -> None:
    api, _, _ = client
    schema_response = await api.get("/openapi.json")
    assert schema_response.status_code == 200
    schema = schema_response.json()
    validate(schema)
    assert set(schema["paths"]) == {
        "/sources",
        "/sources/health",
        "/sources/{id}/search",
        "/sources/{id}/manga/{manga_id}",
        "/sources/{id}/chapters/{chapter_id}/pages",
        "/sources/{id}/chapters/{chapter_id}/pages/{index}/image",
        "/recap/status",
        "/recap/tts-key",
        "/recap/voices",
        "/recap/ocr-jobs",
        "/recap/render-jobs",
        "/recap/jobs",
        "/recap/jobs/{job_id}",
        "/recap/jobs/{job_id}/progress",
        "/recap/jobs/{job_id}/video",
    }
    assert (await api.get("/docs")).status_code == 200
    assert (await api.get("/redoc")).status_code == 200


async def test_security_headers_request_id_and_cors(
    client: tuple[httpx.AsyncClient, StubAdapter, StubAdapter],
) -> None:
    api, _, _ = client
    response = await api.get(
        "/sources",
        headers={"X-Request-ID": "fixture-request-1", "Origin": "http://localhost:3000"},
    )
    assert response.headers["X-Request-ID"] == "fixture-request-1"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert "Content-Security-Policy" in response.headers
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-credentials" not in response.headers
    disallowed = await api.get("/sources", headers={"Origin": "https://evil.test"})
    assert "access-control-allow-origin" not in disallowed.headers


async def test_inbound_log_contains_required_fields_without_query(
    client: tuple[httpx.AsyncClient, StubAdapter, StubAdapter],
) -> None:
    api, _, _ = client
    with capture_logs() as logs:
        await api.get("/sources/primary/search", params={"q": "secret-query"})
    event = next(item for item in logs if item["event"] == "inbound_request")
    assert event["source"] == "primary"
    assert event["endpoint"] == "/sources/primary/search"
    assert event["status"] == 200
    assert event["latency_ms"] >= 0
    assert "request_id" in event
    assert "fallback_used" in event
    assert "secret-query" not in repr(logs)


class CrashAdapter(StubAdapter):
    async def search(self, query: str, *, lang: str, page: int, limit: int):  # type: ignore[no-untyped-def]
        raise RuntimeError("sensitive implementation detail")


async def test_unexpected_error_is_safe_problem_json(settings: Settings, fake_redis: Redis) -> None:
    api, _ = build_api(settings, fake_redis, CrashAdapter("primary"), chain="primary")
    async with api:
        response = await api.get("/sources/primary/search", params={"q": "x"})
    assert response.status_code == 500
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["detail"] == "The request could not be completed"
    assert "sensitive implementation detail" not in response.text
    assert response.headers["X-Content-Type-Options"] == "nosniff"
