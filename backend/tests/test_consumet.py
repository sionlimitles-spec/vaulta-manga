import pytest
import respx

from app.sources.adapters.consumet import ConsumetAdapter
from app.sources.adapters.utils import decode_opaque
from app.sources.http import SourceHttpClient
from tests.conftest import fixture_json
from tests.contract import assert_detail_contract, assert_pages_contract, assert_search_contract


@pytest.fixture
def adapter(source_http: SourceHttpClient) -> ConsumetAdapter:
    return ConsumetAdapter("https://consumet.test", ["mangapill"], source_http, 10)


async def test_search_encodes_native_slash_id_as_url_safe_token(
    adapter: ConsumetAdapter, mocked_routes: respx.MockRouter
) -> None:
    mocked_routes.get("https://consumet.test/manga/mangapill/One%20Piece").respond(
        json=fixture_json("consumet_search.json")
    )
    result = await adapter.search("One Piece", lang="id", page=1, limit=20)
    assert_search_contract(result)
    token = result.items[0].id
    assert "/" not in token
    assert (
        decode_opaque(token, frozenset({"provider", "manga_id"}))["manga_id"] == "manga/one-piece"
    )


async def test_detail_pages_and_health_stay_on_same_provider(
    adapter: ConsumetAdapter, mocked_routes: respx.MockRouter
) -> None:
    mocked_routes.get("https://consumet.test/manga/mangapill/One%20Piece").respond(
        json=fixture_json("consumet_search.json")
    )
    result = await adapter.search("One Piece", lang="id", page=1, limit=20)
    manga_id = result.items[0].id
    mocked_routes.get("https://consumet.test/manga/mangapill/info").respond(
        json=fixture_json("consumet_detail.json")
    )
    detail = await adapter.get_manga(
        manga_id,
        lang="id",
        chapter_page=1,
        chapter_limit=1,
        chapter_order="asc",
    )
    assert_detail_contract(detail)
    assert detail.chapters[0].number == 1
    assert detail.chapter_pagination.total == 2
    assert detail.chapter_pagination.has_next is True
    chapter_id = detail.chapters[0].id
    assert (
        decode_opaque(chapter_id, frozenset({"provider", "chapter_id"}))["chapter_id"]
        == "chapter/1"
    )
    mocked_routes.get("https://consumet.test/manga/mangapill/read").respond(
        json=fixture_json("consumet_pages.json")
    )
    mocked_routes.get("https://consumet.test/").respond(json={"message": "ok"})
    pages = await adapter.get_pages(chapter_id, lang="id")
    health = await adapter.healthcheck()
    assert_pages_contract(pages)
    assert pages[0].headers == {
        "Referer": "https://consumet.test/",
        "User-Agent": "FixtureAgent",
    }
    assert health.status == "healthy"


async def test_explicit_has_next_false_is_not_overridden_by_nonempty_results(
    adapter: ConsumetAdapter, mocked_routes: respx.MockRouter
) -> None:
    payload = fixture_json("consumet_search.json")
    payload["hasNextPage"] = False
    mocked_routes.get("https://consumet.test/manga/mangapill/One%20Piece").respond(json=payload)
    result = await adapter.search("One Piece", lang="id", page=1, limit=20)
    assert result.has_next is False


async def test_unexpected_json_shape_is_parse_error(
    adapter: ConsumetAdapter, mocked_routes: respx.MockRouter
) -> None:
    from app.sources.exceptions import SourceParseError

    mocked_routes.get("https://consumet.test/manga/mangapill/One%20Piece").respond(json=[])
    with pytest.raises(SourceParseError):
        await adapter.search("One Piece", lang="id", page=1, limit=20)


async def test_unconfigured_consumet_is_disabled_without_public_default(
    source_http: SourceHttpClient,
) -> None:
    adapter = ConsumetAdapter(None, ["mangapill"], source_http, 1)
    assert adapter.configured is False
    assert adapter.base_url is None


async def test_disallowed_provider_token_is_rejected(adapter: ConsumetAdapter) -> None:
    from app.sources.adapters.utils import encode_opaque
    from app.sources.exceptions import SourceNotFound

    token = encode_opaque({"provider": "other", "manga_id": "manga/1"})
    with pytest.raises(SourceNotFound):
        await adapter.get_manga(
            token,
            lang="id",
            chapter_page=1,
            chapter_limit=100,
            chapter_order="asc",
        )
