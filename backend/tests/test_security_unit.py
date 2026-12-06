import pytest
import respx
from pydantic import ValidationError
from structlog.testing import capture_logs

from app.config import Settings
from app.sources.adapters.utils import decode_opaque, encode_opaque, image_headers
from app.sources.http import SourceHttpClient


@pytest.mark.parametrize(
    "field",
    [
        "mangadex_base_url",
        "nyora_base_url",
        "consumet_base_url",
        "komiku_base_url",
        "westmanga_base_url",
    ],
)
def test_source_urls_reject_embedded_credentials(field: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: "https://user:password@example.com"})


def test_source_urls_only_allow_http_and_https() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, consumet_base_url="file:///etc/passwd")


def test_opaque_identifier_removes_userinfo_sensitive_query_and_fragment() -> None:
    token = encode_opaque(
        {
            "upstream": "komiku",
            "url": "https://user:password@upstream.test/manga/1?token=secret&page=1#fragment",
            "manga_id": "manga/1",
        }
    )
    assert "/" not in token
    decoded = decode_opaque(token, frozenset({"upstream", "url", "manga_id"}))
    assert decoded["url"] == "https://upstream.test/manga/1?page=1"
    assert "password" not in token
    assert "secret" not in token


def test_page_headers_are_strictly_allowlisted() -> None:
    headers = image_headers(
        {
            "referer": "https://source.test/",
            "USER-AGENT": "Agent",
            "Authorization": "secret",
            "Cookie": "secret",
            "X-Forwarded-For": "127.0.0.1",
        }
    )
    assert headers == {"Referer": "https://source.test/", "User-Agent": "Agent"}


async def test_outbound_log_fields_exclude_query_and_credentials(
    source_http: SourceHttpClient,
) -> None:
    with respx.mock(assert_all_called=True) as router:
        router.get("https://upstream.test/data").respond(json={"ok": True})
        with capture_logs() as logs:
            await source_http.get(
                "mangadex",
                "https://upstream.test/data?api_key=do-not-log",
                rate=5,
                headers={"Authorization": "do-not-log"},
            )
    event = next(item for item in logs if item["event"] == "outbound_request")
    assert event["source"] == "mangadex"
    assert event["endpoint"] == "/data"
    assert event["status"] == 200
    assert event["latency_ms"] >= 0
    assert "fallback_used" in event
    assert "request_id" in event
    assert "do-not-log" not in repr(logs)
