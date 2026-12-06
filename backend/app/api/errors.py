from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logging import fallback_context, get_logger, request_id_context
from app.sources.exceptions import SourceError
from app.sources.schemas import ProblemDetails, SourceAttempt

logger = get_logger(__name__)


def problem_response(
    request: Request,
    *,
    status: int,
    title: str,
    detail: str,
    code: str,
    attempts: list[SourceAttempt] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    problem = ProblemDetails(
        title=title,
        status=status,
        detail=detail,
        instance=request.url.path,
        code=code,
        request_id=request_id_context.get(),
        attempts=attempts or [],
        fallback_used=fallback_context.get(),
    )
    return JSONResponse(
        status_code=status,
        content=problem.model_dump(mode="json"),
        media_type="application/problem+json",
        headers=headers,
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(SourceError)
    async def source_error_handler(request: Request, exc: SourceError) -> JSONResponse:
        raw_attempts = exc.context.get("attempts", [])
        attempts = [SourceAttempt.model_validate(item) for item in raw_attempts]
        headers = None
        if exc.retry_after is not None:
            headers = {"Retry-After": str(max(0, int(exc.retry_after)))}
        return problem_response(
            request,
            status=exc.status_code,
            title=exc.title,
            detail=exc.detail,
            code=exc.code,
            attempts=attempts,
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        fields = [
            ".".join(str(part) for part in error.get("loc", ()))
            for error in exc.errors()
        ]
        detail = f"Invalid request parameters: {', '.join(fields)}"
        return problem_response(
            request,
            status=422,
            title="Request validation failed",
            detail=detail,
            code="validation_error",
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        titles = {404: "Resource not found", 405: "Method not allowed"}
        return problem_response(
            request,
            status=exc.status_code,
            title=titles.get(exc.status_code, "HTTP request failed"),
            detail=str(exc.detail),
            code="http_error",
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled_request_error",
            error_type=type(exc).__name__,
            request_id=request_id_context.get(),
        )
        return problem_response(
            request,
            status=500,
            title="Internal server error",
            detail="The request could not be completed",
            code="internal_error",
        )


def error_openapi_responses() -> dict[int | str, dict[str, Any]]:
    model = {"$ref": "#/components/schemas/ProblemDetails"}
    problem = {
        "model": ProblemDetails,
        "content": {"application/problem+json": {"schema": model}},
    }
    return {
        404: {"description": "Not found", **problem},
        422: {"description": "Invalid request", **problem},
        502: {"description": "Upstream error", **problem},
        503: {"description": "Source unavailable", **problem},
        504: {"description": "Upstream timeout", **problem},
    }
