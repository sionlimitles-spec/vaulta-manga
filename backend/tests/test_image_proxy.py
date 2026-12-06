from collections.abc import AsyncIterator

import httpx
import pytest
import respx
from redis.asyncio import Redis

from app.config import Settings
from app.main import create_app
from app.sources.cache import ResponseCache
from app.sources.registry import SourceRegistry
from app.sources.schemas import PageImage
from app.sources.service import SourceService
from tests.helpers import StubAdapter


async def image_api(
    settings: Settings,
    redis: Redis,
    pages: list[PageImage],
) -> AsyncIterator[tuple[httpx.AsyncClient, httpx.AsyncClient]]:
    app = create_app(settings, redis_client=redis)
    primary = StubAdapter("primary", pages_behavior=pages)
    app.state.service = SourceService(
        SourceRegistry([primary]),
        ResponseCache(redis),
        settings.model_copy(update={"fallback_chain": "primary"}),
    )
    async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as upstream:
        app.state.http_client = upstream
        app.state.settings = settings
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as api:
            yield api, upstream


def fixture_page(**changes: object) -> PageImage:
    values: dict[str, object] = {
        "index": 0,
        "url": "https://images.test/001.jpg",
        "headers": {
            "Referer": "https://source.test/",
            "User-Agent": "FixtureAgent",
            "Authorization": "do-not-forward",
            "Cookie": "do-not-forward",
        },
    }
    values.update(changes)
    return PageImage.model_validate(values)


async def test_image_proxy_streams_adapter_url_with_allowlisted_headers(
    settings: Settings, fake_redis: Redis
) -> None:
    async for api, upstream in image_api(settings, fake_redis, [fixture_page()]):
        upstream.cookies.set("session", "do-not-forward", domain="images.test", path="/")
        upstream.headers["Authorization"] = "do-not-forward"
        with respx.mock(assert_all_called=True) as router:
            route = router.get("https://images.test/001.jpg").respond(
                200,
                content=b"\x89PNG\r\n\x1a\nfixture",
                headers={"Content-Type": "image/png"},
            )
            response = await api.get(
                "/sources/primary/chapters/chapter-1/pages/0/image?url=https://evil.test"
            )
        assert response.status_code == 200
        assert response.content == b"\x89PNG\r\n\x1a\nfixture"
        assert response.headers["content-type"].startswith("image/png")
        request = route.calls.last.request
        assert request.headers["Referer"] == "https://source.test/"
        assert request.headers["User-Agent"] == "FixtureAgent"
        assert "Authorization" not in request.headers
        assert "Cookie" not in request.headers


async def test_image_proxy_rejects_unknown_index_without_fetching(
    settings: Settings, fake_redis: Redis
) -> None:
    async for api, _ in image_api(settings, fake_redis, [fixture_page()]):
        with respx.mock(assert_all_called=False) as router:
            route = router.get("https://images.test/001.jpg")
            response = await api.get("/sources/primary/chapters/chapter-1/pages/9/image")
        assert response.status_code == 404
        assert route.called is False


@pytest.mark.parametrize(
    ("page", "content_type", "expected"),
    [
        (fixture_page(), "text/html", 502),
        (fixture_page(), "image/svg+xml", 502),
        (fixture_page(url="file:///etc/passwd"), "image/jpeg", 502),
        (fixture_page(url="https://user:pass@images.test/001.jpg"), "image/jpeg", 502),
        (fixture_page(url="http://127.0.0.1/001.jpg"), "image/jpeg", 502),
    ],
)
async def test_image_proxy_rejects_unsafe_upstream_or_content(
    page: PageImage,
    content_type: str,
    expected: int,
    settings: Settings,
    fake_redis: Redis,
) -> None:
    async for api, _ in image_api(settings, fake_redis, [page]):
        with respx.mock(assert_all_called=False) as router:
            if page.url.startswith("https://images.test"):
                router.get(page.url).respond(
                    200, content=b"not-image", headers={"Content-Type": content_type}
                )
            response = await api.get("/sources/primary/chapters/chapter-1/pages/0/image")
        assert response.status_code == expected
        assert response.headers["content-type"].startswith("application/problem+json")


async def test_image_proxy_rejects_oversized_content_length(
    settings: Settings, fake_redis: Redis
) -> None:
    settings = settings.model_copy(update={"image_max_bytes": 1024})
    async for api, _ in image_api(settings, fake_redis, [fixture_page()]):
        with respx.mock(assert_all_called=True) as router:
            router.get("https://images.test/001.jpg").respond(
                200,
                content=b"x",
                headers={"Content-Type": "image/jpeg", "Content-Length": "2048"},
            )
            response = await api.get("/sources/primary/chapters/chapter-1/pages/0/image")
        assert response.status_code == 502
        assert response.json()["code"] == "image_response_rejected"


async def test_image_proxy_limits_stream_without_content_length(
    settings: Settings, fake_redis: Redis
) -> None:
    settings = settings.model_copy(update={"image_max_bytes": 1024})

    async def chunks() -> AsyncIterator[bytes]:
        yield b"x" * 1024
        yield b"x" * 1024

    async for api, _ in image_api(settings, fake_redis, [fixture_page()]):
        with respx.mock(assert_all_called=True) as router:
            router.get("https://images.test/001.jpg").mock(
                side_effect=lambda request: httpx.Response(
                    200,
                    content=chunks(),
                    headers={"Content-Type": "image/jpeg"},
                    request=request,
                )
            )
            response = await api.get("/sources/primary/chapters/chapter-1/pages/0/image")
        assert response.status_code == 200
        assert len(response.content) <= 1024


async def test_image_proxy_timeout_is_504(settings: Settings, fake_redis: Redis) -> None:
    async for api, _ in image_api(settings, fake_redis, [fixture_page()]):
        with respx.mock(assert_all_called=True) as router:
            router.get("https://images.test/001.jpg").mock(side_effect=httpx.ReadTimeout("timeout"))
            response = await api.get("/sources/primary/chapters/chapter-1/pages/0/image")
        assert response.status_code == 504
        assert response.headers["content-type"].startswith("application/problem+json")
