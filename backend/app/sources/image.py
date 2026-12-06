import asyncio
import ipaddress
import time
from collections.abc import AsyncIterator
from urllib.parse import urlsplit

import httpx
from fastapi.responses import StreamingResponse

from app.config import Settings
from app.logging import fallback_context, get_logger, request_id_context
from app.sources.adapters.utils import image_headers
from app.sources.exceptions import (
    ImageResponseError,
    SourceError,
    SourceNotFound,
    SourceRateLimited,
    SourceTimeout,
)
from app.sources.schemas import PageImage

logger = get_logger(__name__)
ALLOWED_IMAGE_TYPES = frozenset(
    {"image/avif", "image/gif", "image/jpeg", "image/png", "image/webp"}
)


class ImageProxy:
    def __init__(self, client: httpx.AsyncClient, settings: Settings) -> None:
        self.client = client
        self.settings = settings

    async def stream(self, source_id: str, page: PageImage) -> StreamingResponse:
        url = self._validated_url(page.url)
        started = time.perf_counter()
        status = 0
        upstream: httpx.Response | None = None
        try:
            request = self.client.build_request(
                "GET",
                url,
                headers=image_headers(page.headers),
                timeout=self.settings.image_timeout_seconds,
            )
            request.headers.pop("Authorization", None)
            request.headers.pop("Cookie", None)
            async with asyncio.timeout(self.settings.image_timeout_seconds):
                upstream = await self.client.send(request, stream=True)
            status = upstream.status_code
            if upstream.status_code >= 400:
                await upstream.aclose()
                self._raise_upstream_status(source_id, upstream.status_code)
            content_type = upstream.headers.get("Content-Type", "").split(";", 1)[0].lower()
            content_length = self._content_length(upstream)
            if content_type not in ALLOWED_IMAGE_TYPES:
                await upstream.aclose()
                raise ImageResponseError(
                    "Upstream did not return a supported image", source=source_id
                )
            if content_length is not None and content_length > self.settings.image_max_bytes:
                await upstream.aclose()
                raise ImageResponseError("Upstream image exceeds the size limit", source=source_id)
        except TimeoutError as exc:
            if upstream is not None:
                await upstream.aclose()
            raise SourceTimeout("Image upstream timed out", source=source_id) from exc
        except httpx.TimeoutException as exc:
            if upstream is not None:
                await upstream.aclose()
            raise SourceTimeout("Image upstream timed out", source=source_id) from exc
        except httpx.NetworkError as exc:
            if upstream is not None:
                await upstream.aclose()
            raise SourceError("Could not connect to image upstream", source=source_id) from exc
        finally:
            logger.info(
                "outbound_request",
                source=source_id,
                endpoint=urlsplit(url).path,
                latency_ms=round((time.perf_counter() - started) * 1000, 2),
                status=status,
                fallback_used=fallback_context.get(),
                request_id=request_id_context.get(),
            )

        assert upstream is not None

        async def body() -> AsyncIterator[bytes]:
            total = 0
            try:
                async with asyncio.timeout(self.settings.image_timeout_seconds):
                    async for chunk in upstream.aiter_bytes():
                        remaining = self.settings.image_max_bytes - total
                        if remaining <= 0:
                            break
                        if len(chunk) > remaining:
                            total += remaining
                            yield chunk[:remaining]
                            logger.warning("image_stream_truncated", source=source_id)
                            break
                        total += len(chunk)
                        yield chunk
            except (TimeoutError, httpx.HTTPError) as exc:
                logger.warning(
                    "image_stream_ended_early",
                    source=source_id,
                    error_type=type(exc).__name__,
                )
            finally:
                await upstream.aclose()

        return StreamingResponse(
            body(),
            media_type=content_type,
            headers={"Cache-Control": "private, max-age=60"},
        )

    def _validated_url(self, value: str) -> str:
        parsed = urlsplit(value)
        unsafe = (
            parsed.scheme not in {"http", "https"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or self._private_host(parsed.hostname)
        )
        if unsafe:
            raise ImageResponseError("Image URL failed safety validation")
        return value

    @staticmethod
    def _private_host(host: str) -> bool:
        if host.lower() == "localhost" or host.lower().endswith(".localhost"):
            return True
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            return False
        return (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or address.is_unspecified
        )

    @staticmethod
    def _content_length(response: httpx.Response) -> int | None:
        value = response.headers.get("Content-Length")
        if value is None:
            return None
        try:
            return int(value)
        except ValueError:
            return None

    @staticmethod
    def _raise_upstream_status(source_id: str, status: int) -> None:
        if status == 404:
            raise SourceNotFound("Image was not found upstream", source=source_id)
        if status == 429:
            raise SourceRateLimited("Image upstream rate limit exceeded", source=source_id)
        raise SourceError(f"Image upstream returned HTTP {status}", source=source_id)
