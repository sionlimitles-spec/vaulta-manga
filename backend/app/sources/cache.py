import hashlib
import json
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.logging import get_logger

logger = get_logger(__name__)


def canonical_params(params: dict[str, Any]) -> str:
    return json.dumps(params, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def cache_key(source_id: str, operation: str, params: dict[str, Any]) -> str:
    digest = hashlib.sha256(canonical_params(params).encode()).hexdigest()
    return f"src:{source_id}:{operation}:{digest}"


class ResponseCache:
    def __init__(self, redis: Redis | None) -> None:
        self.redis = redis

    async def get(self, key: str) -> dict[str, Any] | None:
        if self.redis is None:
            return None
        try:
            raw = await self.redis.get(key)
            if raw is None:
                return None
            value = json.loads(raw)
            return value if isinstance(value, dict) else None
        except (RedisError, ValueError, TypeError) as exc:
            logger.warning("cache_read_failed", error_type=type(exc).__name__)
            return None

    async def set(self, key: str, value: dict[str, Any], ttl: int) -> None:
        if self.redis is None:
            return
        try:
            await self.redis.set(key, json.dumps(value, separators=(",", ":")), ex=ttl)
        except (RedisError, ValueError, TypeError) as exc:
            logger.warning("cache_write_failed", error_type=type(exc).__name__)
