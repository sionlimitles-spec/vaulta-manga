from unittest.mock import AsyncMock

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.sources.cache import ResponseCache, cache_key, canonical_params


def test_cache_key_is_canonical_and_operation_scoped() -> None:
    first = cache_key("mangadex", "search", {"q": "x", "page": 1})
    second = cache_key("mangadex", "search", {"page": 1, "q": "x"})
    other = cache_key("mangadex", "detail", {"page": 1, "q": "x"})
    assert first == second
    assert first != other
    assert first.startswith("src:mangadex:search:")
    assert canonical_params({"b": 2, "a": 1}) == '{"a":1,"b":2}'


async def test_cache_roundtrip_and_ttl(fake_redis: Redis) -> None:
    cache = ResponseCache(fake_redis)
    await cache.set("key", {"ok": True, "value": {"x": 1}}, 30)
    assert await cache.get("key") == {"ok": True, "value": {"x": 1}}
    assert 0 < await fake_redis.ttl("key") <= 30


async def test_cache_fail_open_on_read_and_write() -> None:
    redis = AsyncMock()
    redis.get.side_effect = RedisError("down")
    redis.set.side_effect = RedisError("down")
    cache = ResponseCache(redis)
    assert await cache.get("key") is None
    await cache.set("key", {"ok": True}, 5)
    redis.get.assert_awaited_once()
    redis.set.assert_awaited_once()


async def test_invalid_cached_json_is_ignored(fake_redis: Redis) -> None:
    await fake_redis.set("key", "not-json")
    assert await ResponseCache(fake_redis).get("key") is None
