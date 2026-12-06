import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import yaml
from bs4 import BeautifulSoup, Tag

from app.sources.adapter import SourceAdapter
from app.sources.adapters.utils import (
    absolute_url,
    as_dict,
    decode_opaque,
    encode_opaque,
    image_headers,
    parse_datetime,
    parse_error,
    text,
)
from app.sources.exceptions import SourceNotFound, SourceParseError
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


def normalize_indonesian_slug(value: str) -> str:
    slug = value.strip("/").split("/")[-1]
    suffix = "-bahasa-indonesia"
    return slug[: -len(suffix)] if slug.endswith(suffix) else slug


class HtmlSourceAdapter(SourceAdapter):
    supported_languages = frozenset({"id"})
    experimental = True

    def __init__(
        self,
        base_url: str,
        http: SourceHttpClient,
        rate: float,
        selector_path: Path,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.http = http
        self.rate = rate
        loaded = yaml.safe_load(selector_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError(f"Invalid selector file: {selector_path}")
        self.selectors: dict[str, Any] = loaded

    @property
    def configured(self) -> bool:
        return bool(self.base_url)

    async def search(self, query: str, *, lang: str, page: int, limit: int) -> SearchResult:
        config = as_dict(self.selectors.get("search"))
        path = text(config.get("page_path" if page > 1 else "path"), "/").format(page=page)
        endpoint = text(config.get("url"))
        target = urljoin(f"{self.base_url}/", (endpoint or path).lstrip("/"))
        self._assert_allowed(target)
        params: dict[str, Any] = {text(config.get("query_param"), "s"): query}
        params.update(
            {str(key): str(value) for key, value in as_dict(config.get("params")).items()}
        )
        response = await self.http.get(
            self.id,
            target,
            rate=self.rate,
            params=params,
        )
        soup = self._soup(response.content)
        raw_items = soup.select(text(config.get("item")))
        items = [self._summary(item, config) for item in raw_items[:limit]]
        next_selector = text(config.get("next"))
        has_next = bool(soup.select_one(next_selector)) if next_selector else len(raw_items) > limit
        return SearchResult(
            items=items,
            page=page,
            limit=limit,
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
        identifier = self._decode(manga_id, "manga")
        response = await self.http.get(
            self.id,
            urljoin(f"{self.base_url}/", identifier["path"].lstrip("/")),
            rate=self.rate,
        )
        soup = self._soup(response.content)
        config = as_dict(self.selectors.get("detail"))
        title = self._select_text(soup, text(config.get("title")))
        if not title:
            raise parse_error(self.id)
        raw_chapters = soup.select(text(config.get("chapters", {}).get("item")))
        chapters = [
            chapter
            for item in raw_chapters
            if (
                chapter := self._chapter(
                    manga_id, item, as_dict(config.get("chapters")), lang
                )
            )
            is not None
        ]
        chapters.sort(
            key=lambda item: self._chapter_number(item.number),
            reverse=chapter_order == "desc",
        )
        start = (chapter_page - 1) * chapter_limit
        return MangaDetail(
            id=manga_id,
            source=self.id,
            title=title,
            alt_titles=self._select_texts(soup, text(config.get("alt_titles"))),
            cover_url=self._select_image(soup, text(config.get("cover"))),
            status=self._select_text(soup, text(config.get("status"))) or "unknown",
            tags=self._select_texts(soup, text(config.get("tags"))),
            description=self._select_text(soup, text(config.get("description"))) or None,
            original_language="id",
            authors=self._select_texts(soup, text(config.get("authors"))),
            chapters=chapters[start : start + chapter_limit],
            chapter_pagination=Pagination(
                page=chapter_page,
                limit=chapter_limit,
                total=len(chapters),
                has_next=start + chapter_limit < len(chapters),
            ),
        )

    async def get_pages(self, chapter_id: str, *, lang: str | None) -> list[PageImage]:
        identifier = self._decode(chapter_id, "chapter")
        response = await self.http.get(
            self.id,
            urljoin(f"{self.base_url}/", identifier["path"].lstrip("/")),
            rate=self.rate,
        )
        soup = self._soup(response.content)
        config = as_dict(self.selectors.get("pages"))
        skip_pattern = text(config.get("skip"))
        skip_re = re.compile(skip_pattern) if skip_pattern else None
        pages: list[PageImage] = []
        for image in soup.select(text(config.get("images"))):
            url = self._image_url(image, config.get("attributes"))
            if not url or url.startswith("data:"):
                continue
            if skip_re and skip_re.search(url):
                continue
            width = self._optional_int(image.get("width"))
            height = self._optional_int(image.get("height"))
            pages.append(
                PageImage(
                    index=len(pages),
                    url=url,
                    width=width,
                    height=height,
                    headers=image_headers({}, default_referer=f"{self.base_url}/"),
                )
            )
        return pages

    async def healthcheck(self) -> SourceHealth:
        await self.http.get(self.id, f"{self.base_url}/", rate=self.rate)
        return SourceHealth(status="healthy", checked_at=datetime.now(UTC))

    def _summary(self, item: Tag, config: dict[str, Any]) -> MangaSummary:
        link = item.select_one(text(config.get("link")))
        href = text(link.get("href")) if link else ""
        title = self._select_text(item, text(config.get("title")))
        if not href or not title:
            raise parse_error(self.id)
        return MangaSummary(
            id=self._identifier("manga", href),
            source=self.id,
            title=title,
            cover_url=self._select_image(item, text(config.get("cover"))),
            status=self._select_text(item, text(config.get("status"))) or "unknown",
            tags=self._select_texts(item, text(config.get("tags"))),
            description=self._select_text(item, text(config.get("description"))) or None,
            original_language="id",
        )

    def _chapter(
        self, manga_id: str, item: Tag, config: dict[str, Any], lang: str
    ) -> Chapter | None:
        link = item.select_one(text(config.get("link")))
        href = text(link.get("href")) if link else ""
        if not href:
            return None
        title = self._select_text(item, text(config.get("title"))) or (
            link.get_text(" ", strip=True) if link else ""
        )
        match = re.search(text(config.get("number_pattern"), r"(\d+(?:\.\d+)?)"), title)
        published_selector = text(config.get("published"))
        published_node = item.select_one(published_selector) if published_selector else None
        published_value = (
            published_node.get(text(config.get("published_attr"), "datetime"), "")
            if published_node
            else None
        )
        return Chapter(
            id=self._identifier("chapter", href),
            source=self.id,
            manga_id=manga_id,
            number=float(match.group(1)) if match else None,
            title=title or None,
            language=lang,
            published_at=parse_datetime(published_value),
            page_count=None,
        )

    def _assert_allowed(self, url: str) -> None:
        target = urlsplit(url)
        if (
            target.scheme not in {"http", "https"}
            or target.username
            or target.password
            or not target.hostname
        ):
            raise parse_error(self.id)

    def _identifier(self, kind: str, href: str) -> str:
        path = urlsplit(urljoin(f"{self.base_url}/", href)).path
        return encode_opaque({"kind": kind, "path": path, "slug": normalize_indonesian_slug(path)})

    def _decode(self, value: str, expected_kind: str) -> dict[str, str]:
        try:
            identifier = decode_opaque(value, frozenset({"kind", "path", "slug"}))
        except SourceParseError as exc:
            raise SourceNotFound(f"Invalid {self.id} identifier", source=self.id) from exc
        path = identifier["path"]
        if identifier["kind"] != expected_kind or not path.startswith("/") or ".." in path:
            raise SourceNotFound(f"Invalid {self.id} identifier", source=self.id)
        return identifier

    @staticmethod
    def _soup(content: bytes) -> BeautifulSoup:
        return BeautifulSoup(content, "html.parser")

    @staticmethod
    def _select_text(root: BeautifulSoup | Tag, selector: str) -> str:
        if not selector:
            return ""
        node = root.select_one(selector)
        return node.get_text(" ", strip=True) if node else ""

    @staticmethod
    def _select_texts(root: BeautifulSoup | Tag, selector: str) -> list[str]:
        if not selector:
            return []
        return [
            item.get_text(" ", strip=True)
            for item in root.select(selector)
            if item.get_text(" ", strip=True)
        ]

    def _select_image(self, root: BeautifulSoup | Tag, selector: str) -> str | None:
        node = root.select_one(selector) if selector else None
        return self._image_url(node, ["data-src", "data-lazy-src", "src"]) if node else None

    def _image_url(self, node: Tag | None, attributes: Any) -> str | None:
        if node is None:
            return None
        candidates = attributes if isinstance(attributes, list) else ["data-src", "src"]
        for attribute in candidates:
            value = absolute_url(self.base_url, node.get(text(attribute)))
            if value:
                return value
        return None

    @staticmethod
    def _chapter_number(value: float | None) -> float:
        return value if value is not None else -1.0

    @staticmethod
    def _optional_int(value: Any) -> int | None:
        try:
            return int(value) if value is not None else None
        except (TypeError, ValueError):
            return None
