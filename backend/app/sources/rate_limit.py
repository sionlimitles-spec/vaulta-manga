import asyncio
import time
from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.logging import get_logger

logger = get_logger(__name__)

TOKEN_BUCKET_LUA = """
local tokens = tonumber(redis.call('HGET', KEYS[1], 'tokens'))
local updated = tonumber(redis.call('HGET', KEYS[1], 'updated'))
local now = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local burst = tonumber(ARGV[3])
if tokens == nil then tokens = burst end
if updated == nil then updated = now end
tokens = math.min(burst, tokens + math.max(0, now - updated) * rate)
if tokens >= 1 then
  tokens = tokens - 1
  redis.call('HSET', KEYS[1], 'tokens', tokens, 'updated', now)
  redis.call('PEXPIRE', KEYS[1], math.ceil(math.max(2000, burst / rate * 2000)))
  return {1, 0}
end
local wait_ms = math.ceil((1 - tokens) / rate * 1000)
redis.call('HSET', KEYS[1], 'tokens', tokens, 'updated', now)
redis.call('PEXPIRE', KEYS[1], math.ceil(math.max(2000, burst / rate * 2000)))
return {0, wait_ms}
"""


@dataclass
class LocalBucket:
    tokens: float
    updated: float


class TokenBucketLimiter:
    def __init__(self, redis: Redis | None) -> None:
        self.redis = redis
        self._local: dict[str, LocalBucket] = {}
        self._lock = asyncio.Lock()

    async def acquire(self, source_id: str, rate: float) -> None:
        burst = max(1.0, rate)
        while True:
            wait = await self._redis_acquire(source_id, rate, burst)
            if wait is None:
                wait = await self._local_acquire(source_id, rate, burst)
            if wait <= 0:
                return
            await asyncio.sleep(wait)

    async def _redis_acquire(self, source_id: str, rate: float, burst: float) -> float | None:
        if self.redis is None:
            return None
        try:
            result = await self.redis.eval(
                TOKEN_BUCKET_LUA,
                1,
                f"rate:{source_id}",
                time.time(),
                rate,
                burst,
            )
            allowed, wait_ms = int(result[0]), int(result[1])
            return 0.0 if allowed else max(0.001, wait_ms / 1000)
        except (RedisError, ValueError, TypeError, IndexError) as exc:
            logger.warning(
                "rate_limiter_redis_fallback",
                source=source_id,
                error_type=type(exc).__name__,
            )
            return None

    async def _local_acquire(self, source_id: str, rate: float, burst: float) -> float:
        async with self._lock:
            now = time.monotonic()
            bucket = self._local.get(source_id, LocalBucket(tokens=burst, updated=now))
            bucket.tokens = min(burst, bucket.tokens + max(0.0, now - bucket.updated) * rate)
            bucket.updated = now
            if bucket.tokens >= 1:
                bucket.tokens -= 1
                self._local[source_id] = bucket
                return 0.0
            wait = (1 - bucket.tokens) / rate
            self._local[source_id] = bucket
            return max(0.001, wait)
