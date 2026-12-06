from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from openapi_spec_validator import validate

from app.config import Settings
from app.main import create_app

from ..payloads import CHAPTER_ID, MANGADEX_DETAIL, MANGADEX_FEED, MANGADEX_PAGES, MANGADEX_SEARCH


@pytest.fixture
async def api(
    settings: Settings,
    redis_client,
    http_client: httpx.AsyncClient,
) -> AsyncIterator[httpx.AsyncClient]:
    config = settings.model_copy(
        update={
            "mangadex_base_url": "https://api.mangadex.org",
            "fallback_chain": "mangadex",
        }
    )
    app = create_app(config, redis_client=redis_client, http_client=http_client)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client:
            yield client


@respx.mock
async def test_sources_and_health_endpoints(api: httpx.AsyncClient) -> None:
    respx.get("https://api.mangadex.org/ping").mock(return_value=httpx.Response(200, text="pong"))

    sources = await api.get("/sources")
    health = await api.get("/sources/health")

    assert sources.status_code == 200
    assert len(sources.json()["data"]) == 5
    assert sources.json()["data"][0]["attribution"]["text"] == "Powered by MangaDex"
    assert health.status_code == 200
    assert health.json()["data"]["status"] == "degraded"
    assert health.json()["data"]["sources"][0]["health"]["status"] == "healthy"


@respx.mock
async def test_search_detail_and_pages_contract(api: httpx.AsyncClient) -> None:
    manga_id = "11111111-1111-1111-1111-111111111111"
    respx.get("https://api.mangadex.org/manga").mock(
        return_value=httpx.Response(200, json=MANGADEX_SEARCH)
    )
    respx.get(f"https://api.mangadex.org/manga/{manga_id}").mock(
        return_value=httpx.Response(200, json=MANGADEX_DETAIL)
    )
    respx.get(f"https://api.mangadex.org/manga/{manga_id}/feed").mock(
        return_value=httpx.Response(200, json=MANGADEX_FEED)
    )
    respx.get(f"https://api.mangadex.org/at-home/server/{CHAPTER_ID}").mock(
        return_value=httpx.Response(200, json=MANGADEX_PAGES)
    )

    search = await api.get("/sources/mangadex/search", params={"q": "Frieren", "lang": "id"})
    detail = await api.get(f"/sources/mangadex/manga/{manga_id}", params={"lang": "id"})
    pages = await api.get(f"/sources/mangadex/chapters/{CHAPTER_ID}/pages")

    assert search.status_code == 200
    assert search.json()["data"]["items"][0]["title"] == "Frieren"
    assert search.json()["meta"]["resolved_source"] == "mangadex"
    assert detail.json()["data"]["chapter_pagination"]["total"] == 1
    assert detail.json()["data"]["chapters"][0]["number"] == 1.5
    assert pages.status_code == 200
    assert len(pages.json()["data"]) == 2
    assert pages.json()["meta"]["cache_hit"] is False


async def test_validation_unknown_source_and_security_headers(api: httpx.AsyncClient) -> None:
    invalid = await api.get("/sources/mangadex/search", params={"q": "x" * 121})
    missing = await api.get("/sources/unknown/search", params={"q": "Frieren"})
    response = await api.get("/sources", headers={"X-Request-ID": "test-request-1"})

    assert invalid.status_code == 422
    assert invalid.headers["content-type"].startswith("application/problem+json")
    assert invalid.json()["code"] == "validation_error"
    assert missing.status_code == 404
    assert missing.json()["code"] == "not_found"
    assert response.headers["x-request-id"] == "test-request-1"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


async def test_openapi_and_interactive_docs(api: httpx.AsyncClient) -> None:
    schema = (await api.get("/openapi.json")).json()
    validate(schema)
    docs = await api.get("/docs")

    assert "/sources/{id}/search" in schema["paths"]
    assert "/sources/{id}/manga/{manga_id}" in schema["paths"]
    assert "/sources/{id}/chapters/{chapter_id}/pages" in schema["paths"]
    assert schema["openapi"].startswith("3.1")
    assert docs.status_code == 200
    assert "swagger-ui" in docs.text.lower()
