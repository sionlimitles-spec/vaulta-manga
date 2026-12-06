import time
from unittest.mock import AsyncMock

import pytest

from redis.exceptions import RedisError

from app.sources.rate_limit import TokenBucketLimiter


async def test_local_bucket_consumes_and_replenishes_tokens() -> None:
    limiter = TokenBucketLimiter(None)
    first = await limiter._local_acquire("mangadex", 5, 5)
    second = await limiter._local_acquire("mangadex", 5, 5)
    assert first == 0
    assert second == 0
    assert limiter._local["mangadex"].tokens == pytest.approx(3, abs=0.01)


async def test_redis_token_bucket_is_shared_by_limiter_instances() -> None:
    redis = AsyncMock()
    redis.eval.side_effect = [[1, 0], [0, 200]]
    first = TokenBucketLimiter(redis)
    second = TokenBucketLimiter(redis)
    assert await first._redis_acquire("consumet", 1, 1) == 0
    assert await second._redis_acquire("consumet", 1, 1) == 0.2
    assert redis.eval.await_count == 2
    first_args = redis.eval.await_args_list[0].args
    second_args = redis.eval.await_args_list[1].args
    assert first_args[2] == second_args[2] == "rate:consumet"
    assert isinstance(first_args[3], float)
    assert isinstance(second_args[3], float)


async def test_limiter_uses_unix_time_for_distributed_bucket() -> None:
    redis = AsyncMock()
    redis.eval.return_value = [1, 0]
    limiter = TokenBucketLimiter(redis)
    before = time.time()
    await limiter.acquire("mangadex", 5)
    timestamp = redis.eval.await_args.args[3]
    assert before - 1 <= timestamp <= time.time() + 1


async def test_redis_failure_falls_back_to_local_bucket() -> None:
    redis = AsyncMock()
    redis.eval.side_effect = RedisError("down")
    limiter = TokenBucketLimiter(redis)
    await limiter.acquire("komiku", 10)
    assert "komiku" in limiter._local
