from typing import Any


class SourceError(Exception):
    status_code = 502
    code = "upstream_error"
    title = "Upstream source error"

    def __init__(
        self,
        detail: str,
        *,
        source: str | None = None,
        retry_after: float | None = None,
        context: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(detail)
        self.detail = detail
        self.source = source
        self.retry_after = retry_after
        self.context = context or {}

    def cache_dump(self) -> dict[str, Any]:
        return {
            "kind": type(self).__name__,
            "detail": self.detail,
            "source": self.source,
            "retry_after": self.retry_after,
            "context": self.context,
        }

    @classmethod
    def from_cache(cls, data: dict[str, Any]) -> "SourceError":
        error_types: dict[str, type[SourceError]] = {
            item.__name__: item
            for item in (
                SourceError,
                SourceNotFound,
                UnsupportedLanguage,
                SourceUnavailable,
                SourceTimeout,
                SourceRateLimited,
                SourceParseError,
            )
        }
        error_type = error_types.get(str(data.get("kind")), SourceError)
        return error_type(
            str(data.get("detail", "Upstream source error")),
            source=data.get("source") if isinstance(data.get("source"), str) else None,
            retry_after=float(data["retry_after"]) if data.get("retry_after") is not None else None,
            context=data.get("context") if isinstance(data.get("context"), dict) else {},
        )


class SourceNotFound(SourceError):
    status_code = 404
    code = "not_found"
    title = "Resource not found"


class UnsupportedLanguage(SourceError):
    status_code = 422
    code = "unsupported_language"
    title = "Language is not supported"


class SourceUnavailable(SourceError):
    status_code = 503
    code = "source_unavailable"
    title = "Source is unavailable"


class SourceTimeout(SourceError):
    status_code = 504
    code = "upstream_timeout"
    title = "Upstream source timed out"


class SourceRateLimited(SourceError):
    status_code = 503
    code = "upstream_rate_limited"
    title = "Upstream source rate limit exceeded"


class ImageResponseError(SourceError):
    code = "image_response_rejected"
    title = "Image response was rejected"


class SourceParseError(SourceError):
    status_code = 502
    code = "upstream_parse_error"
    title = "Could not parse upstream response"
