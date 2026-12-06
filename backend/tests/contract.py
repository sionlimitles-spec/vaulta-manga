import re

from app.sources.schemas import MangaDetail, PageImage, SearchResult

URL_SAFE_TOKEN = re.compile(r"^[A-Za-z0-9_-]+$")


def assert_search_contract(result: SearchResult, *, page: int = 1, limit: int = 20) -> None:
    assert result.page == page
    assert result.limit == limit
    assert isinstance(result.has_next, bool)
    for item in result.items:
        assert item.id
        assert item.title
        assert item.source
        assert URL_SAFE_TOKEN.fullmatch(item.id), item.id


def assert_detail_contract(detail: MangaDetail) -> None:
    assert detail.id
    assert detail.chapter_pagination.page >= 1
    assert detail.chapter_pagination.limit >= 1
    for chapter in detail.chapters:
        assert chapter.id
        assert chapter.manga_id == detail.id
        assert URL_SAFE_TOKEN.fullmatch(chapter.id), chapter.id


def assert_pages_contract(pages: list[PageImage]) -> None:
    assert [item.index for item in pages] == list(range(len(pages)))
    for page in pages:
        assert page.url.startswith(("https://", "http://"))
        assert set(page.headers).issubset({"Referer", "User-Agent"})
