from typing import TypeVar

from app.logging import fallback_context, request_id_context
from app.sources.schemas import ApiEnvelope, ResponseMeta, SourceAttempt

T = TypeVar("T")


def envelope(
    data: T,
    *,
    requested_source: str | None = None,
    resolved_source: str | None = None,
    attempts: list[SourceAttempt] | None = None,
    cached: bool = False,
) -> ApiEnvelope[T]:
    return ApiEnvelope(
        data=data,
        meta=ResponseMeta(
            request_id=request_id_context.get(),
            requested_source=requested_source,
            resolved_source=resolved_source,
            attempts=attempts or [],
            fallback_used=fallback_context.get(),
            cache_hit=cached,
        ),
    )
