from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest
from nyora import AsyncNyora
from nyora.models import Manga, MangaChapter, MangaDetails, MangaPage, SearchPage, Source

from app.config import Settings
from app.sources.adapters.nyora import NyoraAdapter
from app.sources.adapters.utils import decode_opaque
from app.sources.exceptions import SourceUnavailable
from app.sources.rate_limit import TokenBucketLimiter
from tests.contract import assert_detail_contract, assert_pages_contract, assert_search_contract


def nyora_models() -> tuple[Source, Manga, MangaDetails, list[MangaPage]]:
    source = Source(id="komiku", name="Komiku", lang="id")
    manga = Manga(
        id="native/manga-1",
        title="Nyora Fixture",
        url="https://upstream.test/manga/native/manga-1",
        cover_url="https://images.nyora.test/cover.jpg",
        state="ongoing",
        authors=["Nyora Author"],
        description="Mocked Nyora",
        tags=[{"name": "Action"}],
    )
    chapter = MangaChapter(
        id="native/chapter-1",
        title="Chapter 1",
        number=1,
        url="https://upstream.test/chapter/native/chapter-1",
        upload_date=1704067200000,
    )
    details = MangaDetails(manga=manga, chapters=[chapter])
    pages = [
        MangaPage(
            url="https://images.nyora.test/001.jpg",
            headers={
                "Referer": "https://upstream.test/",
                "Cookie": "do-not-forward",
                "Authorization": "do-not-forward",
            },
        )
    ]
    return source, manga, details, pages


def fake_nyora_client() -> tuple[AsyncNyora, SimpleNamespace]:
    source, manga, details, pages = nyora_models()
    sources = SimpleNamespace(
        list=AsyncMock(
            return_value=[
                source,
                Source(id="westmanga", name="Wrong language", lang="en"),
                Source(id="other", name="Not allowed", lang="id"),
            ]
        )
    )
    manga_service = SimpleNamespace(
        search=AsyncMock(return_value=SearchPage(entries=[manga], has_next_page=True)),
        details=AsyncMock(return_value=details),
        pages=AsyncMock(return_value=pages),
    )
    raw = SimpleNamespace(
        sources=sources,
        manga=manga_service,
        health=AsyncMock(return_value={"status": "ok"}),
        close=AsyncMock(),
    )
    return cast(AsyncNyora, raw), raw


@pytest.fixture
def adapter(settings: Settings) -> NyoraAdapter:
    client, _ = fake_nyora_client()
    return NyoraAdapter(
        "https://nyora.test",
        ["komiku", "westmanga"],
        TokenBucketLimiter(None),
        settings,
        client=client,
    )


async def test_search_filters_allowlist_and_indonesian_language(adapter: NyoraAdapter) -> None:
    result = await adapter.search("Nyora", lang="id", page=1, limit=20)
    assert_search_contract(result)
    assert result.has_next is True
    raw = cast(SimpleNamespace, adapter.client)
    assert raw.manga.search.await_count == 1
    assert raw.manga.search.await_args.args[0] == "komiku"
    token = result.items[0].id
    assert "/" not in token
    decoded = decode_opaque(token, frozenset({"upstream", "url", "manga_id"}))
    assert decoded["manga_id"] == "native/manga-1"


async def test_detail_pages_health_and_close(adapter: NyoraAdapter) -> None:
    search = await adapter.search("Nyora", lang="id", page=1, limit=20)
    detail = await adapter.get_manga(
        search.items[0].id,
        lang="id",
        chapter_page=1,
        chapter_limit=100,
        chapter_order="asc",
    )
    assert_detail_contract(detail)
    assert detail.authors == ["Nyora Author"]
    pages = await adapter.get_pages(detail.chapters[0].id, lang="id")
    assert_pages_contract(pages)
    assert pages[0].headers == {"Referer": "https://upstream.test/"}
    health = await adapter.healthcheck()
    assert health.status == "healthy"
    raw = cast(SimpleNamespace, adapter.client)
    await adapter.close()
    raw.close.assert_awaited_once()


async def test_missing_base_url_does_not_instantiate_client(settings: Settings) -> None:
    adapter = NyoraAdapter(None, ["komiku"], TokenBucketLimiter(None), settings)
    assert adapter.configured is False
    assert adapter.client is None
    with pytest.raises(SourceUnavailable):
        await adapter.search("x", lang="id", page=1, limit=20)
