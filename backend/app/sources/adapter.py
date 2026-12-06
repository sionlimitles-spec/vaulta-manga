from abc import ABC, abstractmethod

from app.sources.schemas import (
    Attribution,
    MangaDetail,
    PageImage,
    SearchResult,
    SourceHealth,
    SourceInfo,
)


class SourceAdapter(ABC):
    id: str
    name: str
    supported_languages: frozenset[str]
    experimental: bool = False
    attribution: Attribution | None = None

    @property
    @abstractmethod
    def configured(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def search(
        self, query: str, *, lang: str, page: int, limit: int
    ) -> SearchResult:
        raise NotImplementedError

    @abstractmethod
    async def get_manga(
        self,
        manga_id: str,
        *,
        lang: str,
        chapter_page: int,
        chapter_limit: int,
        chapter_order: str,
    ) -> MangaDetail:
        raise NotImplementedError

    @abstractmethod
    async def get_pages(self, chapter_id: str, *, lang: str | None) -> list[PageImage]:
        raise NotImplementedError

    @abstractmethod
    async def healthcheck(self) -> SourceHealth:
        raise NotImplementedError

    def info(self, health: SourceHealth | None = None) -> SourceInfo:
        return SourceInfo(
            id=self.id,
            name=self.name,
            enabled=self.configured,
            experimental=self.experimental,
            languages=sorted(self.supported_languages),
            attribution=self.attribution,
            health=health,
        )

    async def close(self) -> None:
        return None
