import json
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import fakeredis.aioredis
import httpx
import pytest
import respx
from redis.asyncio import Redis

from app.config import Settings
from app.sources.http import SourceHttpClient
from app.sources.rate_limit import TokenBucketLimiter

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        mangadex_base_url="https://mangadex.test",
        komiku_base_url="https://komiku.test",
        westmanga_base_url="https://westmanga.test",
        http_max_retries=0,
        retry_backoff_seconds=0,
        max_retry_after_seconds=0,
        mangadex_rate_per_second=5,
        nyora_rate_per_second=10,
        consumet_rate_per_second=10,
        local_rate_per_second=10,
    )


@pytest.fixture
def fake_redis() -> Redis:
    return fakeredis.aioredis.FakeRedis(decode_responses=True)


@pytest.fixture
def redis_client(fake_redis: Redis) -> Redis:
    return fake_redis


@pytest.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as client:
        yield client


@pytest.fixture
def mocked_routes() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False, assert_all_mocked=True) as router:
        yield router


@pytest.fixture
async def source_http(
    settings: Settings, fake_redis: Redis
) -> AsyncIterator[SourceHttpClient]:
    async with httpx.AsyncClient(follow_redirects=False, trust_env=False) as client:
        yield SourceHttpClient(client, TokenBucketLimiter(fake_redis), settings)


def fixture_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")
