import pytest
import respx

from app.sources.adapters.mangadex import MangaDexAdapter
from app.sources.exceptions import SourceParseError
from app.sources.http import SourceHttpClient
from tests.conftest import fixture_json
from tests.contract import assert_detail_contract, assert_pages_contract, assert_search_contract

MANGA_ID = "11111111-1111-1111-1111-111111111111"
CHAPTER_ID = "22222222-2222-2222-2222-222222222222"


@pytest.fixture
def adapter(source_http: SourceHttpClient) -> MangaDexAdapter:
    return MangaDexAdapter("https://mangadex.test", source_http, 5)


async def test_search_maps_mangadex_fixture_and_required_parameters(
    adapter: MangaDexAdapter, mocked_routes: respx.MockRouter
) -> None:
    route = mocked_routes.get("https://mangadex.test/manga").respond(
        json=fixture_json("mangadex_search.json")
    )
    result = await adapter.search("Fixture", lang="id", page=1, limit=20)
    assert_search_contract(result)
    assert result.total == 21
    assert result.has_next is True
    assert result.items[0].title == "Fixture Manga"
    assert result.items[0].tags == ["Action"]
    assert result.items[0].cover_url is not None
    request = route.calls.last.request
    assert request.url.params.get_list("availableTranslatedLanguage[]") == ["id"]
    assert request.url.params.get("hasAvailableChapters") == "true"
    assert request.url.params.get_list("contentRating[]") == ["safe", "suggestive"]
    assert request.url.params.get_list("includes[]") == ["cover_art", "author"]


async def test_detail_maps_authors_chapters_and_pagination(
    adapter: MangaDexAdapter, mocked_routes: respx.MockRouter
) -> None:
    mocked_routes.get(f"https://mangadex.test/manga/{MANGA_ID}").respond(
        json=fixture_json("mangadex_detail.json")
    )
    feed = mocked_routes.get(f"https://mangadex.test/manga/{MANGA_ID}/feed").respond(
        json=fixture_json("mangadex_feed.json")
    )
    detail = await adapter.get_manga(
        MANGA_ID,
        lang="id",
        chapter_page=1,
        chapter_limit=100,
        chapter_order="asc",
    )
    assert_detail_contract(detail)
    assert detail.authors == ["Fixture Author"]
    assert detail.chapters[0].number == 1.5
    assert detail.chapters[0].page_count == 12
    assert detail.chapter_pagination.total == 1
    assert feed.calls.last.request.url.params["order[chapter]"] == "asc"


async def test_pages_and_health_use_mocked_endpoints(
    adapter: MangaDexAdapter, mocked_routes: respx.MockRouter
) -> None:
    mocked_routes.get(f"https://mangadex.test/at-home/server/{CHAPTER_ID}").respond(
        json=fixture_json("mangadex_pages.json")
    )
    mocked_routes.get("https://mangadex.test/ping").respond(text="pong")
    pages = await adapter.get_pages(CHAPTER_ID, lang="id")
    health = await adapter.healthcheck()
    assert_pages_contract(pages)
    assert pages[0].url.endswith("/data/hash123/001.jpg")
    assert health.status == "healthy"


async def test_invalid_json_becomes_structured_parse_error(
    adapter: MangaDexAdapter, mocked_routes: respx.MockRouter
) -> None:
    mocked_routes.get("https://mangadex.test/manga").respond(text="not-json")
    with pytest.raises(SourceParseError):
        await adapter.search("x", lang="id", page=1, limit=20)


async def test_http_404_is_not_rewritten_as_parse_error(
    adapter: MangaDexAdapter, mocked_routes: respx.MockRouter
) -> None:
    mocked_routes.get("https://mangadex.test/manga").respond(404, json={"result": "error"})
    with pytest.raises(Exception) as caught:
        await adapter.search("missing", lang="id", page=1, limit=20)
    assert caught.value.status_code == 404
