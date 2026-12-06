import asyncio
from datetime import UTC, datetime

from app.sources.adapter import SourceAdapter
from app.sources.exceptions import SourceError
from app.sources.schemas import (
    Chapter,
    MangaDetail,
    MangaSummary,
    PageImage,
    Pagination,
    SearchResult,
    SourceHealth,
)


def search_result(source: str, *, empty: bool = False) -> SearchResult:
    items = (
        []
        if empty
        else [MangaSummary(id=f"{source}-manga", source=source, title=f"{source} title")]
    )
    return SearchResult(items=items, page=1, limit=20, total=len(items), has_next=False)


def manga_detail(source: str, manga_id: str = "manga-1") -> MangaDetail:
    chapter = Chapter(
        id="chapter-1",
        source=source,
        manga_id=manga_id,
        number=1,
        title="Chapter 1",
        language="id",
    )
    return MangaDetail(
        id=manga_id,
        source=source,
        title="Fixture title",
        chapters=[chapter],
        chapter_pagination=Pagination(page=1, limit=100, total=1),
    )


def page_images() -> list[PageImage]:
    return [
        PageImage(
            index=0,
            url="https://images.test/001.jpg",
            headers={"Referer": "https://source.test/"},
        ),
        PageImage(index=1, url="https://images.test/002.jpg"),
    ]


class StubAdapter(SourceAdapter):
    def __init__(
        self,
        source_id: str,
        *,
        languages: frozenset[str] = frozenset({"id", "en"}),
        configured: bool = True,
        search_behavior: SearchResult | SourceError | None = None,
        detail_behavior: MangaDetail | SourceError | None = None,
        pages_behavior: list[PageImage] | SourceError | None = None,
        health_delay: float = 0,
    ) -> None:
        self.id = source_id
        self.name = source_id.title()
        self.supported_languages = languages
        self._configured = configured
        self.search_behavior = search_behavior or search_result(source_id)
        self.detail_behavior = detail_behavior or manga_detail(source_id)
        self.pages_behavior = pages_behavior or page_images()
        self.health_delay = health_delay
        self.search_calls = 0
        self.detail_calls = 0
        self.pages_calls = 0
        self.health_calls = 0
        self.closed = False

    @property
    def configured(self) -> bool:
        return self._configured

    async def search(self, query: str, *, lang: str, page: int, limit: int) -> SearchResult:
        self.search_calls += 1
        if isinstance(self.search_behavior, SourceError):
            raise self.search_behavior
        return self.search_behavior

    async def get_manga(
        self,
        manga_id: str,
        *,
        lang: str,
        chapter_page: int,
        chapter_limit: int,
        chapter_order: str,
    ) -> MangaDetail:
        self.detail_calls += 1
        if isinstance(self.detail_behavior, SourceError):
            raise self.detail_behavior
        return self.detail_behavior

    async def get_pages(self, chapter_id: str, *, lang: str | None) -> list[PageImage]:
        self.pages_calls += 1
        if isinstance(self.pages_behavior, SourceError):
            raise self.pages_behavior
        return self.pages_behavior

    async def healthcheck(self) -> SourceHealth:
        self.health_calls += 1
        if self.health_delay:
            await asyncio.sleep(self.health_delay)
        return SourceHealth(status="healthy", checked_at=datetime.now(UTC))

    async def close(self) -> None:
        self.closed = True
