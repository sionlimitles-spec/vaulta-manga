import asyncio
import random
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.config import Settings
from app.logging import fallback_context, get_logger, request_id_context
from app.sources.exceptions import (
    SourceError,
    SourceNotFound,
    SourceRateLimited,
    SourceTimeout,
)
from app.sources.rate_limit import TokenBucketLimiter

logger = get_logger(__name__)


class SourceHttpClient:
    def __init__(
        self,
        client: httpx.AsyncClient,
        limiter: TokenBucketLimiter,
        settings: Settings,
    ) -> None:
        self.client = client
        self.limiter = limiter
        self.settings = settings

    async def get(
        self,
        source_id: str,
        url: str,
        *,
        rate: float,
        params: dict[str, Any] | list[tuple[str, Any]] | None = None,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        started = time.perf_counter()
        status = 0
        endpoint = urlsplit(url).path
        try:
            async with asyncio.timeout(self.settings.request_budget_seconds):
                for attempt in range(self.settings.http_max_retries + 1):
                    await self.limiter.acquire(source_id, rate)
                    try:
                        request = self.client.build_request(
                            "GET",
                            url,
                            params=params,
                            headers=headers,
                            timeout=self.settings.http_timeout_seconds,
                        )
                        request.headers.pop("Authorization", None)
                        request.headers.pop("Cookie", None)
                        response = await self.client.send(request)
                        status = response.status_code
                        if (
                            not self._should_retry(status)
                            or attempt >= self.settings.http_max_retries
                        ):
                            retry_after = (
                                self._retry_after(response) if status == 429 else None
                            )
                            return self._raise_for_status(
                                source_id, response, retry_after=retry_after
                            )
                        delay = self._retry_delay(response, attempt)
                    except (httpx.TimeoutException, httpx.NetworkError) as exc:
                        if attempt >= self.settings.http_max_retries:
                            if isinstance(exc, httpx.TimeoutException):
                                raise SourceTimeout(
                                    "Upstream request timed out", source=source_id
                                ) from exc
                            raise SourceError(
                                "Could not connect to upstream source", source=source_id
                            ) from exc
                        delay = self.settings.retry_backoff_seconds * (
                            2.0**attempt
                        ) + random.uniform(0, 0.1)
                    await asyncio.sleep(delay)
        except TimeoutError as exc:
            raise SourceTimeout("Upstream request budget exhausted", source=source_id) from exc
        finally:
            logger.info(
                "outbound_request",
                source=source_id,
                endpoint=endpoint,
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
                status=status,
                fallback_used=fallback_context.get(),
                request_id=request_id_context.get(),
            )
        raise SourceError("Upstream request failed", source=source_id)

    @staticmethod
    def _should_retry(status: int) -> bool:
        return status == 429 or status >= 500

    def _retry_delay(self, response: httpx.Response, attempt: int) -> float:
        retry_after = self._retry_after(response)
        if retry_after is not None:
            return retry_after
        return self.settings.retry_backoff_seconds * (2.0**attempt) + random.uniform(0, 0.1)

    def _retry_after(self, response: httpx.Response) -> float | None:
        value = response.headers.get("Retry-After")
        if not value:
            return None
        try:
            seconds = float(value)
        except ValueError:
            try:
                seconds = (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds()
            except (TypeError, ValueError):
                return None
        return min(self.settings.max_retry_after_seconds, max(0.0, seconds))

    @staticmethod
    def _raise_for_status(
        source_id: str,
        response: httpx.Response,
        *,
        retry_after: float | None = None,
    ) -> httpx.Response:
        if response.status_code < 400:
            return response
        if response.status_code == 404:
            raise SourceNotFound("Resource was not found upstream", source=source_id)
        if response.status_code == 429:
            raise SourceRateLimited(
                "Upstream rate limit exceeded", source=source_id, retry_after=retry_after
            )
        if response.status_code >= 500:
            raise SourceError(f"Upstream returned HTTP {response.status_code}", source=source_id)
        raise SourceError(
            f"Upstream rejected request with HTTP {response.status_code}", source=source_id
        )
