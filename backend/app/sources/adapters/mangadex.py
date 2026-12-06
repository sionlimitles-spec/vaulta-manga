from datetime import UTC, datetime
from typing import Any

import httpx

from app.sources.adapter import SourceAdapter
from app.sources.adapters.utils import (
    as_dict,
    as_list,
    localized,
    parse_datetime,
    parse_error,
    text,
)
from app.sources.http import SourceHttpClient
from app.sources.schemas import (
    Attribution,
    Chapter,
    MangaDetail,
    MangaSummary,
    PageImage,
    Pagination,
    SearchResult,
    SourceHealth,
)


class MangaDexAdapter(SourceAdapter):
    id = "mangadex"
    name = "MangaDex"
    supported_languages = frozenset({"id", "en"})
    attribution = Attribution(text="Powered by MangaDex", url="https://mangadex.org")

    def __init__(self, base_url: str, http: SourceHttpClient, rate: float) -> None:
        self.base_url = base_url.rstrip("/")
        self.http = http
        self.rate = rate

    @property
    def configured(self) -> bool:
        return bool(self.base_url)

    async def search(self, query: str, *, lang: str, page: int, limit: int) -> SearchResult:
        params = self._search_params(lang)
        params.extend(
            [
                ("title", query),
                ("limit", limit),
                ("offset", (page - 1) * limit),
                ("order[relevance]", "desc"),
            ]
        )
        response = await self.http.get(
            self.id, f"{self.base_url}/manga", rate=self.rate, params=params
        )
        payload = self._json(response)
        items = [self._summary(item) for item in as_list(payload.get("data"))]
        total = self._integer(payload.get("total"))
        return SearchResult(
            items=items,
            page=page,
            limit=limit,
            total=total,
            has_next=page * limit < total if total is not None else len(items) == limit,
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
        includes = [("includes[]", "cover_art"), ("includes[]", "author")]
        detail_response, feed_response = await self._detail_and_feed(
            manga_id, lang, chapter_page, chapter_limit, chapter_order, includes
        )
        detail_payload = self._json(detail_response)
        feed_payload = self._json(feed_response)
        raw_manga = as_dict(detail_payload.get("data"))
        if not raw_manga:
            raise parse_error(self.id)
        summary = self._summary(raw_manga)
        chapters = [self._chapter(item, manga_id) for item in as_list(feed_payload.get("data"))]
        total = self._integer(feed_payload.get("total"))
        return MangaDetail(
            **summary.model_dump(),
            authors=self._authors(raw_manga),
            chapters=chapters,
            chapter_pagination=Pagination(
                page=chapter_page,
                limit=chapter_limit,
                total=total,
                has_next=(
                    chapter_page * chapter_limit < total
                    if total is not None
                    else len(chapters) == chapter_limit
                ),
            ),
        )

    async def _detail_and_feed(
        self,
        manga_id: str,
        lang: str,
        chapter_page: int,
        chapter_limit: int,
        chapter_order: str,
        includes: list[tuple[str, Any]],
    ) -> tuple[httpx.Response, httpx.Response]:
        import asyncio

        feed_params = self._common_params(lang)
        feed_params.extend(
            [
                ("limit", chapter_limit),
                ("offset", (chapter_page - 1) * chapter_limit),
                ("order[chapter]", chapter_order),
            ]
        )
        return await asyncio.gather(
            self.http.get(
                self.id,
                f"{self.base_url}/manga/{manga_id}",
                rate=self.rate,
                params=includes,
            ),
            self.http.get(
                self.id,
                f"{self.base_url}/manga/{manga_id}/feed",
                rate=self.rate,
                params=feed_params,
            ),
        )

    async def get_pages(self, chapter_id: str, *, lang: str | None) -> list[PageImage]:
        response = await self.http.get(
            self.id, f"{self.base_url}/at-home/server/{chapter_id}", rate=self.rate
        )
        payload = self._json(response)
        base_url = text(payload.get("baseUrl")).rstrip("/")
        chapter = as_dict(payload.get("chapter"))
        chapter_hash = text(chapter.get("hash"))
        filenames = as_list(chapter.get("data"))
        if not base_url or not chapter_hash:
            raise parse_error(self.id)
        return [
            PageImage(
                index=index,
                url=f"{base_url}/data/{chapter_hash}/{text(filename)}",
                headers={},
            )
            for index, filename in enumerate(filenames)
            if text(filename)
        ]

    async def healthcheck(self) -> SourceHealth:
        started = datetime.now(UTC)
        response = await self.http.get(self.id, f"{self.base_url}/ping", rate=self.rate)
        if response.text.strip() != "pong":
            raise parse_error(self.id)
        return SourceHealth(status="healthy", checked_at=started)

    def _search_params(self, lang: str) -> list[tuple[str, Any]]:
        return [
            ("availableTranslatedLanguage[]", lang),
            ("hasAvailableChapters", "true"),
            ("contentRating[]", "safe"),
            ("contentRating[]", "suggestive"),
            ("includes[]", "cover_art"),
            ("includes[]", "author"),
        ]

    def _common_params(self, lang: str) -> list[tuple[str, Any]]:
        return [
            ("translatedLanguage[]", lang),
            ("contentRating[]", "safe"),
            ("contentRating[]", "suggestive"),
            ("includes[]", "cover_art"),
            ("includes[]", "author"),
        ]

    def _json(self, response: httpx.Response) -> dict[str, Any]:
        try:
            payload = response.json()
        except ValueError as exc:
            raise parse_error(self.id, exc) from exc
        if not isinstance(payload, dict):
            raise parse_error(self.id)
        return payload

    def _summary(self, raw: Any) -> MangaSummary:
        item = as_dict(raw)
        attributes = as_dict(item.get("attributes"))
        manga_id = text(item.get("id"))
        if not manga_id or not attributes:
            raise parse_error(self.id)
        cover = next(
            (
                as_dict(as_dict(rel).get("attributes")).get("fileName")
                for rel in as_list(item.get("relationships"))
                if as_dict(rel).get("type") == "cover_art"
            ),
            None,
        )
        tags = [
            localized(as_dict(as_dict(tag).get("attributes")).get("name"))
            for tag in as_list(attributes.get("tags"))
        ]
        return MangaSummary(
            id=manga_id,
            source=self.id,
            title=localized(attributes.get("title")),
            alt_titles=[
                localized(entry)
                for entry in as_list(attributes.get("altTitles"))
                if localized(entry)
            ],
            cover_url=(
                f"https://uploads.mangadex.org/covers/{manga_id}/{text(cover)}" if cover else None
            ),
            status=text(attributes.get("status")) or "unknown",
            tags=[tag for tag in tags if tag],
            description=localized(attributes.get("description")) or None,
            original_language=text(attributes.get("originalLanguage")) or None,
        )

    def _chapter(self, raw: Any, manga_id: str) -> Chapter:
        item = as_dict(raw)
        attributes = as_dict(item.get("attributes"))
        chapter_id = text(item.get("id"))
        if not chapter_id:
            raise parse_error(self.id)
        page_count = self._integer(attributes.get("pages"))
        return Chapter(
            id=chapter_id,
            source=self.id,
            manga_id=manga_id,
            number=self._optional_float(attributes.get("chapter")),
            title=text(attributes.get("title")) or None,
            language=text(attributes.get("translatedLanguage")),
            published_at=parse_datetime(attributes.get("publishAt")),
            page_count=page_count,
        )

    @staticmethod
    def _authors(raw: dict[str, Any]) -> list[str]:
        return [
            text(as_dict(as_dict(rel).get("attributes")).get("name"))
            for rel in as_list(raw.get("relationships"))
            if as_dict(rel).get("type") in {"author", "artist"}
            and text(as_dict(as_dict(rel).get("attributes")).get("name"))
        ]

    @staticmethod
    def _integer(value: Any) -> int | None:
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _optional_float(value: Any) -> float | None:
        try:
            return float(value) if value is not None and value != "" else None
        except (TypeError, ValueError):
            return None
