from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query, Request

from app.api.errors import error_openapi_responses
from app.api.responses import envelope
from app.sources.schemas import (
    ApiEnvelope,
    MangaDetail,
    PageImage,
    SearchResult,
    SourceInfo,
    SourcesHealth,
)
from app.sources.service import SourceService

router = APIRouter(prefix="/sources", tags=["sources"])

SourceId = Annotated[str, Path(min_length=1, max_length=32, pattern=r"^[a-z0-9-]+$")]
ResourceId = Annotated[str, Path(min_length=1, max_length=2048)]
Language = Annotated[str, Query(min_length=2, max_length=12, pattern=r"^[a-zA-Z-]+$")]
SearchQuery = Annotated[str, Query(min_length=1, max_length=120)]
Page = Annotated[int, Query(ge=1, le=10000)]
SearchLimit = Annotated[int, Query(ge=1, le=50)]
ChapterLimit = Annotated[int, Query(ge=1, le=100)]


def get_service(request: Request) -> SourceService:
    service = request.app.state.service
    if not isinstance(service, SourceService):
        raise RuntimeError("Source service is not initialized")
    return service


@router.get(
    "",
    response_model=ApiEnvelope[list[SourceInfo]],
    responses=error_openapi_responses(),
)
async def list_sources(request: Request) -> ApiEnvelope[list[SourceInfo]]:
    result = await get_service(request).list_sources()
    return envelope(result)


@router.get(
    "/health",
    response_model=ApiEnvelope[SourcesHealth],
    responses=error_openapi_responses(),
)
async def health_sources(request: Request) -> ApiEnvelope[SourcesHealth]:
    result = await get_service(request).probe_health()
    return envelope(result)


@router.get(
    "/{id}/search",
    response_model=ApiEnvelope[SearchResult],
    responses=error_openapi_responses(),
)
async def search_source(
    request: Request,
    id: SourceId,
    q: SearchQuery,
    lang: Language = "id",
    page: Page = 1,
    limit: SearchLimit = 20,
) -> ApiEnvelope[SearchResult]:
    result = await get_service(request).search(
        id, query=q, lang=lang.lower(), page=page, limit=limit
    )
    return envelope(
        result.data,
        requested_source=result.requested_source,
        resolved_source=result.resolved_source,
        attempts=result.attempts,
        cached=result.cached,
    )


@router.get(
    "/{id}/manga/{manga_id}",
    response_model=ApiEnvelope[MangaDetail],
    responses=error_openapi_responses(),
)
async def manga_detail(
    request: Request,
    id: SourceId,
    manga_id: ResourceId,
    lang: Language = "id",
    chapter_page: Page = 1,
    chapter_limit: ChapterLimit = 100,
    chapter_order: Literal["asc", "desc"] = "asc",
) -> ApiEnvelope[MangaDetail]:
    result = await get_service(request).get_manga(
        id,
        manga_id,
        lang=lang.lower(),
        chapter_page=chapter_page,
        chapter_limit=chapter_limit,
        chapter_order=chapter_order,
    )
    return envelope(
        result.data,
        requested_source=result.requested_source,
        resolved_source=result.resolved_source,
        attempts=result.attempts,
        cached=result.cached,
    )


@router.get(
    "/{id}/chapters/{chapter_id}/pages",
    response_model=ApiEnvelope[list[PageImage]],
    responses=error_openapi_responses(),
)
async def chapter_pages(
    request: Request,
    id: SourceId,
    chapter_id: ResourceId,
    lang: Language | None = None,
) -> ApiEnvelope[list[PageImage]]:
    result = await get_service(request).get_pages(
        id, chapter_id, lang=lang.lower() if lang else None
    )
    return envelope(
        result.data,
        requested_source=result.requested_source,
        resolved_source=result.resolved_source,
        attempts=result.attempts,
        cached=result.cached,
    )
