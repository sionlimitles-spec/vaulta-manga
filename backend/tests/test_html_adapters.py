from collections.abc import Callable

import pytest
import respx

from app.sources.adapters.html import HtmlSourceAdapter, normalize_indonesian_slug
from app.sources.adapters.komiku import KomikuAdapter
from app.sources.adapters.utils import decode_opaque
from app.sources.adapters.westmanga import WestMangaAdapter
from app.sources.http import SourceHttpClient
from tests.conftest import fixture_text
from tests.contract import assert_detail_contract, assert_pages_contract, assert_search_contract

AdapterFactory = Callable[[str, SourceHttpClient, float], HtmlSourceAdapter]


@pytest.mark.parametrize(
    ("prefix", "factory"),
    [("komiku", KomikuAdapter), ("westmanga", WestMangaAdapter)],
)
async def test_html_adapter_full_mocked_flow(
    prefix: str,
    factory: AdapterFactory,
    source_http: SourceHttpClient,
    mocked_routes: respx.MockRouter,
) -> None:
    base_url = f"https://{prefix}.test"
    adapter = factory(base_url, source_http, 10)
    search_url = "https://api.komiku.org/" if prefix == "komiku" else f"{base_url}/"
    search_route = mocked_routes.get(search_url).respond(
        text=fixture_text(f"{prefix}_search.html")
    )
    result = await adapter.search("fixture", lang="id", page=1, limit=20)
    assert_search_contract(result)
    if prefix == "komiku":
        assert search_route.calls.last.request.url.params["post_type"] == "manga"
    assert result.items[0].id
    assert result.has_next is True
    identifier = decode_opaque(result.items[0].id, frozenset({"kind", "path", "slug"}))
    assert identifier["slug"].endswith("-bahasa-indonesia") is False
    detail_path = identifier["path"]
    mocked_routes.get(f"{base_url}{detail_path}").respond(
        text=fixture_text(f"{prefix}_detail.html")
    )
    detail = await adapter.get_manga(
        result.items[0].id,
        lang="id",
        chapter_page=1,
        chapter_limit=1,
        chapter_order="asc",
    )
    assert_detail_contract(detail)
    assert len(detail.chapters) == 1
    assert detail.chapters[0].number == 1
    assert detail.chapter_pagination.total == 2
    chapter = decode_opaque(detail.chapters[0].id, frozenset({"kind", "path", "slug"}))
    assert chapter["slug"].endswith("-bahasa-indonesia") is False
    mocked_routes.get(f"{base_url}{chapter['path']}").respond(
        text=fixture_text(f"{prefix}_pages.html")
    )
    pages = await adapter.get_pages(detail.chapters[0].id, lang="id")
    assert_pages_contract(pages)
    assert pages[0].headers == {"Referer": f"{base_url}/"}


@pytest.mark.parametrize("factory", [KomikuAdapter, WestMangaAdapter])
async def test_html_healthcheck(
    factory: AdapterFactory,
    source_http: SourceHttpClient,
    mocked_routes: respx.MockRouter,
) -> None:
    base_url = "https://komiku.test" if factory is KomikuAdapter else "https://westmanga.test"
    adapter = factory(base_url, source_http, 10)
    mocked_routes.get(f"{base_url}/").respond(text="<html>ok</html>")
    health = await adapter.healthcheck()
    assert health.status == "healthy"


def test_indonesian_suffix_normalization() -> None:
    assert normalize_indonesian_slug("/manga/title-bahasa-indonesia/") == "title"
    assert normalize_indonesian_slug("title") == "title"
