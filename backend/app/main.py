import re
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from starlette.middleware.base import RequestResponseEndpoint

from app import __version__
from app.api.errors import problem_response, register_error_handlers
from app.api.routes.sources import router as sources_router
from app.config import Settings, get_settings
from app.logging import configure_logging, fallback_context, get_logger, request_id_context
from app.recap.routes import router as recap_router
from app.recap.store import InMemoryRecapStore, PostgresRecapStore
from app.sources.adapters.consumet import ConsumetAdapter
from app.sources.adapters.komiku import KomikuAdapter
from app.sources.adapters.mangadex import MangaDexAdapter
from app.sources.adapters.nyora import NyoraAdapter
from app.sources.adapters.westmanga import WestMangaAdapter
from app.sources.cache import ResponseCache
from app.sources.http import SourceHttpClient
from app.sources.rate_limit import TokenBucketLimiter
from app.sources.registry import SourceRegistry
from app.sources.service import SourceService

logger = get_logger(__name__)
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def build_registry(
    settings: Settings, http: SourceHttpClient, limiter: TokenBucketLimiter
) -> SourceRegistry:
    return SourceRegistry(
        [
            MangaDexAdapter(
                settings.mangadex_base_url,
                http,
                settings.mangadex_rate_per_second,
            ),
            NyoraAdapter(
                settings.nyora_base_url,
                settings.nyora_upstreams,
                limiter,
                settings,
            ),
            ConsumetAdapter(
                settings.consumet_base_url,
                settings.consumet_providers,
                http,
                settings.consumet_rate_per_second,
            ),
            KomikuAdapter(
                settings.komiku_base_url,
                http,
                settings.local_rate_per_second,
            ),
            WestMangaAdapter(
                settings.westmanga_base_url,
                http,
                settings.local_rate_per_second,
            ),
        ]
    )


def create_app(
    settings: Settings | None = None,
    *,
    redis_client: Redis | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> FastAPI:
    configure_logging()
    config = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        redis = redis_client or Redis.from_url(
            config.redis_url,
            decode_responses=True,
            socket_connect_timeout=1.0,
            socket_timeout=1.0,
        )
        owns_http = http_client is None
        client = http_client or httpx.AsyncClient(
            follow_redirects=False,
            trust_env=False,
            headers={"User-Agent": "Vaulta/0.1"},
        )
        limiter = TokenBucketLimiter(redis)
        http = SourceHttpClient(client, limiter, config)
        registry = build_registry(config, http, limiter)
        app.state.registry = registry
        app.state.http_client = client
        app.state.service = SourceService(registry, ResponseCache(redis), config)
        if config.recap_database_url:
            recap_store: InMemoryRecapStore | PostgresRecapStore = PostgresRecapStore(
                config.recap_database_url
            )
        else:
            recap_store = InMemoryRecapStore()
        app.state.recap_store = recap_store
        try:
            yield
        finally:
            await registry.close()
            await recap_store.close()
            if owns_http:
                await client.aclose()
            if redis_client is None:
                await redis.aclose()

    app = FastAPI(
        title=config.app_name,
        version=__version__,
        description="Multi-source manga metadata and reader proxy",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "OPTIONS"],
        allow_headers=["Accept", "Content-Type", "X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next: RequestResponseEndpoint) -> Response:
        supplied_id = request.headers.get("X-Request-ID", "")
        request_id = supplied_id if REQUEST_ID_PATTERN.fullmatch(supplied_id) else uuid.uuid4().hex
        request_id_context.set(request_id)
        fallback_context.set(False)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error(
                "unhandled_request_error",
                error_type=type(exc).__name__,
                request_id=request_id,
            )
            response = problem_response(
                request,
                status=500,
                title="Internal server error",
                detail="The request could not be completed",
                code="internal_error",
            )
        latency = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not response.headers.get("Content-Type", "").startswith("text/html"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; frame-ancestors 'none'"
            )
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        logger.info(
            "inbound_request",
            source=request.path_params.get("id"),
            endpoint=request.url.path,
            latency_ms=latency,
            status=response.status_code,
            fallback_used=fallback_context.get(),
            request_id=request_id,
        )
        return response

    app.state.settings = config
    register_error_handlers(app)
    app.include_router(sources_router)
    app.include_router(recap_router)
    return app


app = create_app()
