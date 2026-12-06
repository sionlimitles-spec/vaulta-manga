import base64
import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from app.sources.exceptions import SourceParseError

ALLOWED_IMAGE_HEADERS = {"referer": "Referer", "user-agent": "User-Agent"}
SENSITIVE_QUERY_KEYS = frozenset(
    {
        "access_token",
        "api_key",
        "apikey",
        "auth",
        "authorization",
        "code",
        "cookie",
        "key",
        "password",
        "passwd",
        "secret",
        "session",
        "sig",
        "signature",
        "token",
    }
)


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def text(value: Any, default: str = "") -> str:
    return str(value) if value is not None else default


def localized(value: Any, languages: tuple[str, ...] = ("id", "en")) -> str:
    values = as_dict(value)
    for language in (*languages, *values.keys()):
        item = values.get(language)
        if item:
            return text(item)
    return ""


def parse_datetime(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(text(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def epoch_datetime(value: Any) -> datetime | None:
    try:
        milliseconds = int(value)
    except (TypeError, ValueError):
        return None
    if milliseconds <= 0:
        return None
    return datetime.fromtimestamp(milliseconds / 1000, UTC)


def absolute_url(base_url: str, value: Any) -> str | None:
    candidate = text(value).strip()
    if not candidate:
        return None
    return urljoin(f"{base_url.rstrip('/')}/", candidate)


def image_headers(value: Any, *, default_referer: str | None = None) -> dict[str, str]:
    headers: dict[str, str] = {}
    for key, item in as_dict(value).items():
        normalized = ALLOWED_IMAGE_HEADERS.get(str(key).lower())
        if normalized and item:
            headers[normalized] = text(item)[:2048]
    if default_referer and "Referer" not in headers:
        headers["Referer"] = default_referer
    return headers


def sanitize_url(value: str) -> str:
    try:
        parts = urlsplit(value)
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            return value
        host = parts.hostname
        if ":" in host:
            host = f"[{host}]"
        netloc = f"{host}:{parts.port}" if parts.port is not None else host
        query = urlencode(
            [
                (key, item)
                for key, item in parse_qsl(parts.query, keep_blank_values=True)
                if key.lower() not in SENSITIVE_QUERY_KEYS
            ],
            doseq=True,
        )
        return urlunsplit((parts.scheme, netloc, parts.path, query, ""))
    except ValueError:
        return value


def encode_opaque(parts: dict[str, str]) -> str:
    cleaned = {key: sanitize_url(value) for key, value in parts.items()}
    raw = json.dumps(cleaned, sort_keys=True, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_opaque(value: str, required: frozenset[str]) -> dict[str, str]:
    try:
        padded = value + "=" * (-len(value) % 4)
        decoded = json.loads(base64.urlsafe_b64decode(padded.encode()))
        if not isinstance(decoded, dict) or not required.issubset(decoded):
            raise ValueError("Missing identifier fields")
        result = {
            str(key): sanitize_url(str(item))
            for key, item in decoded.items()
            if isinstance(item, str)
        }
        if not required.issubset(result):
            raise ValueError("Invalid identifier fields")
        return result
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise SourceParseError("Invalid opaque source identifier") from exc


def parse_error(source: str, exc: Exception | None = None) -> SourceParseError:
    error = SourceParseError("Upstream response did not match the expected schema", source=source)
    if exc is not None:
        error.__cause__ = exc
    return error
