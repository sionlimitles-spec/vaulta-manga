from datetime import UTC, datetime, timedelta
from email.utils import format_datetime

import httpx
import pytest
import respx

from app.config import Settings
from app.sources.exceptions import SourceRateLimited, SourceTimeout
from app.sources.http import SourceHttpClient
from app.sources.rate_limit import TokenBucketLimiter


async def test_retry_honors_retry_after_then_returns_success(settings: Settings) -> None:
    settings = settings.model_copy(update={"http_max_retries": 1, "max_retry_after_seconds": 0})
    async with httpx.AsyncClient() as client:
        http = SourceHttpClient(client, TokenBucketLimiter(None), settings)
        with respx.mock(assert_all_called=True) as router:
            route = router.get("https://upstream.test/data").mock(
                side_effect=[
                    httpx.Response(429, headers={"Retry-After": "0"}),
                    httpx.Response(200, json={"ok": True}),
                ]
            )
            response = await http.get("consumet", "https://upstream.test/data", rate=10)
            assert response.status_code == 200
            assert route.call_count == 2


async def test_exhausted_rate_limit_is_structured(source_http: SourceHttpClient) -> None:
    with respx.mock(assert_all_called=True) as router:
        router.get("https://upstream.test/data").respond(429, headers={"Retry-After": "1"})
        with pytest.raises(SourceRateLimited) as caught:
            await source_http.get("consumet", "https://upstream.test/data", rate=10)
        assert caught.value.status_code == 503
        assert caught.value.retry_after == 0


async def test_network_timeout_maps_to_504(settings: Settings) -> None:
    async with httpx.AsyncClient() as client:
        http = SourceHttpClient(client, TokenBucketLimiter(None), settings)
        with respx.mock(assert_all_called=True) as router:
            router.get("https://upstream.test/data").mock(side_effect=httpx.ReadTimeout("timeout"))
            with pytest.raises(SourceTimeout):
                await http.get("mangadex", "https://upstream.test/data", rate=5)


def test_http_date_retry_after_is_supported(source_http: SourceHttpClient) -> None:
    request = httpx.Request("GET", "https://upstream.test")
    date = format_datetime(datetime.now(UTC) + timedelta(seconds=1), usegmt=True)
    response = httpx.Response(429, headers={"Retry-After": date}, request=request)
    delay = source_http._retry_after(response)
    assert delay is not None
    assert 0 <= delay <= 1
