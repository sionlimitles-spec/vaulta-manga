import httpx
import respx

from app.config import Settings
from app.sources.http import SourceHttpClient
from app.sources.rate_limit import TokenBucketLimiter


async def test_shared_client_cookie_jar_and_default_authorization_are_not_forwarded(
    settings: Settings,
) -> None:
    async with httpx.AsyncClient(
        headers={"Authorization": "do-not-forward", "User-Agent": "VaultaTest"}
    ) as client:
        client.cookies.set("session", "do-not-forward", domain="upstream.test", path="/")
        http = SourceHttpClient(client, TokenBucketLimiter(None), settings)
        with respx.mock(assert_all_called=True) as router:
            route = router.get("https://upstream.test/data").respond(json={"ok": True})
            await http.get("mangadex", "https://upstream.test/data", rate=5)
        request = route.calls.last.request
        assert "Authorization" not in request.headers
        assert "Cookie" not in request.headers
        assert request.headers["User-Agent"] == "VaultaTest"
