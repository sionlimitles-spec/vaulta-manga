import asyncio
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

import httpx

from app.sources.adapter import SourceAdapter
from app.sources.adapters.utils import (
    as_dict,
    as_list,
    decode_opaque,
    encode_opaque,
    image_headers,
    parse_error,
    text,
)
from app.sources.exceptions import SourceError, SourceNotFound, SourceParseError
from app.sources.http import SourceHttpClient
from app.sources.schemas import (
    Chapter,
    MangaDetail,
    MangaSummary,
    PageImage,
    Pagination,
    SearchResult,
    SourceHealth,
)


class ConsumetAdapter(SourceAdapter):
    id = "consumet"
    name = "Consumet self-hosted"
    supported_languages = frozenset({"id", "en"})

    def __init__(
        self,
        base_url: str | None,
        providers: list[str],
        http: SourceHttpClient,
        rate: float,
    ) -> None:
        self.base_url = base_url.rstrip("/") if base_url else None
        self.providers = providers
        self.http = http
        self.rate = rate

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.providers)

    async def search(self, query: str, *, lang: str, page: int, limit: int) -> SearchResult:
        if not self.base_url:
            raise SourceNotFound("Consumet is not configured", source=self.id)
        outcomes = await asyncio.gather(
            *(self._search_provider(provider, query, page) for provider in self.providers),
            return_exceptions=True,
        )
        errors = [item for item in outcomes if isinstance(item, SourceError)]
        successes = [item for item in outcomes if isinstance(item, SearchResult)]
        if not successes:
            if errors:
                raise errors[0]
            raise SourceError("Consumet providers did not return a response", source=self.id)
        items = [item for result in successes for item in result.items]
        unique_items = list({f"{item.id}:{item.title}": item for item in items}.values())[:limit]
        return SearchResult(
            items=unique_items,
            page=page,
            limit=limit,
            has_next=any(result.has_next for result in successes),
        )

    async def _search_provider(self, provider: str, query: str, page: int) -> SearchResult:
        assert self.base_url is not None
        url = f"{self.base_url}/manga/{provider}/{quote(query, safe='')}"
        response = await self.http.get(self.id, url, rate=self.rate, params={"page": page})
        payload = self._json(response)
        if not isinstance(payload, dict):
            raise parse_error(self.id)
        raw_items = as_list(payload.get("results"))
        items = [self._summary(provider, item) for item in raw_items]
        has_next = bool(payload.get("hasNextPage", False))
        return SearchResult(
            items=items,
            page=page,
            limit=len(raw_items) or 1,
            has_next=has_next,
        )

    async def get_manga(
        self,
        manga_id: str,
        *,
        lang: str,
        chapter_page: int,
        chapter_limit: int,
        chapter_order: str,
    ) -> MangaDetail:
        identifier = self._decode(manga_id, frozenset({"provider", "manga_id"}))
        provider = identifier["provider"]
        payload = self._json(
            await self.http.get(
                self.id,
                f"{self.base_url}/manga/{provider}/info",
                rate=self.rate,
                params={"id": identifier["manga_id"]},
            )
        )
        summary = self._summary(provider, payload)
        raw_chapters = as_list(payload.get("chapters"))
        chapters = [self._chapter(provider, manga_id, item, lang) for item in raw_chapters]
        chapters.sort(
            key=lambda item: self._chapter_number(item.number),
            reverse=chapter_order == "desc",
        )
        start = (chapter_page - 1) * chapter_limit
        page_chapters = chapters[start : start + chapter_limit]
        return MangaDetail(
            **summary.model_dump(),
            authors=[text(item) for item in as_list(payload.get("authors"))],
            chapters=page_chapters,
            chapter_pagination=Pagination(
                page=chapter_page,
                limit=chapter_limit,
                total=len(chapters),
                has_next=start + chapter_limit < len(chapters),
            ),
        )

    async def get_pages(self, chapter_id: str, *, lang: str | None) -> list[PageImage]:
        identifier = self._decode(chapter_id, frozenset({"provider", "chapter_id"}))
        payload = self._json(
            await self.http.get(
                self.id,
                f"{self.base_url}/manga/{identifier['provider']}/read",
                rate=self.rate,
                params={"chapterId": identifier["chapter_id"]},
            )
        )
        raw_pages = (
            payload
            if isinstance(payload, list)
            else as_list(payload.get("pages", payload.get("results")))
        )
        pages: list[PageImage] = []
        for index, raw in enumerate(raw_pages):
            item = as_dict(raw)
            url = text(item.get("img", item.get("url")))
            if not url:
                continue
            pages.append(
                PageImage(
                    index=index,
                    url=url,
                    width=self._optional_int(item.get("width")),
                    height=self._optional_int(item.get("height")),
                    headers=image_headers(item.get("headerForImage", item.get("headers"))),
                )
            )
        return pages

    async def healthcheck(self) -> SourceHealth:
        if not self.base_url:
            raise SourceNotFound("Consumet is not configured", source=self.id)
        await self.http.get(self.id, f"{self.base_url}/", rate=self.rate)
        return SourceHealth(status="healthy", checked_at=datetime.now(UTC))

    def _summary(self, provider: str, raw: Any) -> MangaSummary:
        item = as_dict(raw)
        manga_id = text(item.get("id"))
        if not manga_id:
            raise parse_error(self.id)
        title_value = item.get("title")
        if isinstance(title_value, dict):
            title = text(title_value.get("english", title_value.get("romaji")))
        else:
            title = text(title_value)
        return MangaSummary(
            id=encode_opaque({"provider": provider, "manga_id": manga_id}),
            source=self.id,
            title=title,
            alt_titles=[text(value) for value in as_list(item.get("altTitles"))],
            cover_url=text(item.get("image", item.get("cover"))) or None,
            status=text(item.get("status")) or "unknown",
            tags=[text(value) for value in as_list(item.get("genres"))],
            description=text(item.get("description")) or None,
            original_language=text(item.get("language")) or None,
        )

    def _chapter(self, provider: str, manga_id: str, raw: Any, lang: str) -> Chapter:
        item = as_dict(raw)
        chapter_id = text(item.get("id"))
        if not chapter_id:
            raise parse_error(self.id)
        number = self._optional_float(item.get("chapter", item.get("number")))
        return Chapter(
            id=encode_opaque({"provider": provider, "chapter_id": chapter_id}),
            source=self.id,
            manga_id=manga_id,
            number=number,
            title=text(item.get("title")) or None,
            language=lang,
            page_count=self._optional_int(item.get("pages")),
        )

    def _decode(self, value: str, required: frozenset[str]) -> dict[str, str]:
        try:
            identifier = decode_opaque(value, required)
        except SourceParseError as exc:
            raise SourceNotFound("Invalid Consumet identifier", source=self.id) from exc
        if identifier["provider"] not in self.providers:
            raise SourceNotFound("Consumet provider is not allowed", source=self.id)
        return identifier

    def _json(self, response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError as exc:
            raise parse_error(self.id, exc) from exc

    @staticmethod
    def _chapter_number(value: float | None) -> float:
        return value if value is not None else -1.0

    @staticmethod
    def _optional_float(value: Any) -> float | None:
        try:
            return float(value) if value is not None and value != "" else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _optional_int(value: Any) -> int | None:
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None
