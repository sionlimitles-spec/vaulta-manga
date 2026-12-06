"""HTTP routes for Nano Recap."""

from __future__ import annotations

import traceback
from collections.abc import AsyncIterator
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from app.config import Settings
from app.logging import get_logger
from app.recap.crypto import CryptoUnavailable, get_crypto
from app.recap.sandbox_client import SandboxLaunchError, launch
from app.recap.schemas import (
    Attribution,
    OcrJobCreate,
    ProgressUpdate,
    RenderJobCreate,
)
from app.recap.store import SET_TTS_KEY, RecapStore, ordered_panels, segments_to_plain

logger = get_logger(__name__)
router = APIRouter(prefix="/recap", tags=["recap"])


def _store(request: Request) -> RecapStore:
    store: RecapStore | None = getattr(request.app.state, "recap_store", None)
    if store is None:
        raise HTTPException(status_code=503, detail="Recap storage is not ready")
    return store


def _settings(request: Request) -> Settings:
    settings = request.app.state.settings
    if not isinstance(settings, Settings):
        raise HTTPException(status_code=503, detail="Recap is not ready")
    return settings


def _api_base(request: Request) -> str:
    base = str(request.base_url).rstrip("/")
    if base.startswith("http://") and "localhost" not in base and "127.0.0.1" not in base:
        base = "https://" + base[len("http://"):]
    return base


@router.get("/status")
async def recap_status(request: Request) -> dict[str, Any]:
    store = _store(request)
    settings = _settings(request)
    tts_configured = (await store.get_setting(SET_TTS_KEY)) is not None
    return {
        "data": {
            "tts_configured": tts_configured,
            "gemini_configured": bool(settings.gemini_api_key),
            "sandbox_configured": bool(settings.recap_sandbox_snapshot),
        }
    }


@router.put("/tts-key", status_code=204)
async def save_tts_key(request: Request, body: dict[str, Any]) -> Response:
    api_key = str(body.get("api_key", "")).strip()
    if not api_key or len(api_key) > 256:
        raise HTTPException(status_code=422, detail="api_key is required")
    try:
        encrypted = get_crypto().encrypt(api_key)
    except CryptoUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    await _store(request).put_setting(SET_TTS_KEY, encrypted)
    logger.info("recap_tts_key_saved")
    return Response(status_code=204)


@router.delete("/tts-key", status_code=204)
async def delete_tts_key(request: Request) -> Response:
    await _store(request).delete_setting(SET_TTS_KEY)
    logger.info("recap_tts_key_deleted")
    return Response(status_code=204)


@router.get("/voices")
async def list_voices(request: Request) -> dict[str, Any]:
    store = _store(request)
    encrypted = await store.get_setting(SET_TTS_KEY)
    if encrypted is None:
        raise HTTPException(status_code=409, detail="ElevenLabs API key is not configured")
    try:
        api_key = get_crypto().decrypt(encrypted)
    except CryptoUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    settings = _settings(request)
    client: httpx.AsyncClient = request.app.state.http_client
    try:
        response = await client.get(
            f"{settings.elevenlabs_base_url}/voices",
            params={"page_size": 100},
            headers={"xi-api-key": api_key},
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="ElevenLabs is unreachable") from exc
    if response.status_code == 401:
        raise HTTPException(status_code=409, detail="ElevenLabs rejected the stored API key")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="ElevenLabs returned an error")
    payload = response.json()
    voices = []
    for item in payload.get("voices", []):
        labels = item.get("labels") or {}
        voices.append(
            {
                "id": item.get("voice_id"),
                "name": item.get("name"),
                "gender": labels.get("gender"),
                "language": labels.get("language"),
                "use_case": labels.get("use_case"),
                "preview_url": item.get("preview_url"),
            }
        )
    return {"data": voices}


@router.post("/ocr-jobs", status_code=202)
async def create_ocr_job(request: Request, body: OcrJobCreate) -> dict[str, Any]:
    settings = _settings(request)
    store = _store(request)
    panels = ordered_panels([panel.model_dump() for panel in body.panels], body.direction)
    if not panels:
        raise HTTPException(status_code=422, detail="At least one crop is required")
    payload = {
        "panels": panels,
        "direction": body.direction,
        "lang": body.lang,
        "manga_title": body.manga_title,
        "chapter_label": body.chapter_label,
    }
    attribution = Attribution(
        source_name=body.source_id,
        source_url="",
        manga_url=body.manga_url,
        chapter_label=body.chapter_label,
    ).model_dump()
    job = await store.create_job(
        kind="ocr",
        source_id=body.source_id,
        chapter_id=body.chapter_id,
        manga_title=body.manga_title,
        chapter_label=body.chapter_label,
        direction=body.direction,
        voice_id=None,
        attribution=attribution,
        payload=payload,
    )
    api_base = _api_base(request)
    try:
        await launch(job, payload, settings, api_base)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        logger.error(
            "recap_job_launch_failed",
            job_id=job.id,
            kind=job.kind,
            error=error[:400],
            traceback=traceback.format_exc()[-1200:],
        )
        await store.update_progress(job.id, status="failed", error=error[:1000])
        if isinstance(exc, SandboxLaunchError):
            raise HTTPException(status_code=502, detail=error) from exc
        raise HTTPException(status_code=502, detail="Recap job could not be started") from exc
    return {"data": job.model_dump(mode="json")}


@router.post("/render-jobs", status_code=202)
async def create_render_job(request: Request, body: RenderJobCreate) -> dict[str, Any]:
    settings = _settings(request)
    store = _store(request)
    ocr_job = await store.get_job(body.ocr_job_id)
    if ocr_job is None or ocr_job.kind != "ocr":
        raise HTTPException(status_code=404, detail="OCR job not found")
    if ocr_job.status != "done":
        raise HTTPException(status_code=409, detail="OCR job is not finished yet")
    record = await store.get_job_payload(body.ocr_job_id)
    if record is None:
        raise HTTPException(status_code=404, detail="OCR job payload not found")
    panels = record["payload"].get("panels", [])
    if not panels:
        raise HTTPException(status_code=409, detail="OCR job has no panels")
    encrypted = await store.get_setting(SET_TTS_KEY)
    if encrypted is None:
        raise HTTPException(status_code=409, detail="ElevenLabs API key is not configured")
    try:
        elevenlabs_key = get_crypto().decrypt(encrypted)
    except CryptoUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    payload = {
        "panels": panels,
        "segments": segments_to_plain(body.segments),
        "voice_id": body.voice_id,
        "manga_title": body.manga_title or ocr_job.manga_title,
        "chapter_label": ocr_job.chapter_label,
        "attribution": record["attribution"],
    }
    job = await store.create_job(
        kind="render",
        source_id=ocr_job.source_id,
        chapter_id=ocr_job.chapter_id,
        manga_title=payload["manga_title"],
        chapter_label=ocr_job.chapter_label,
        direction=ocr_job.direction,
        voice_id=body.voice_id,
        attribution=record["attribution"],
        payload=payload,
    )
    api_base = _api_base(request)
    try:
        await launch(job, payload, settings, api_base, elevenlabs_key=elevenlabs_key)
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        logger.error(
            "recap_job_launch_failed",
            job_id=job.id,
            kind=job.kind,
            error=error[:400],
            traceback=traceback.format_exc()[-1200:],
        )
        await store.update_progress(job.id, status="failed", error=error[:1000])
        if isinstance(exc, SandboxLaunchError):
            raise HTTPException(status_code=502, detail=error) from exc
        raise HTTPException(status_code=502, detail="Recap job could not be started") from exc
    return {"data": job.model_dump(mode="json")}


@router.get("/jobs")
async def list_jobs(request: Request, limit: int = 20) -> dict[str, Any]:
    limit = max(1, min(limit, 50))
    jobs = await _store(request).list_jobs(limit)
    return {"data": [job.model_dump(mode="json") for job in jobs]}


@router.get("/jobs/{job_id}")
async def get_job(request: Request, job_id: str) -> dict[str, Any]:
    job = await _store(request).get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"data": job.model_dump(mode="json")}


@router.post("/jobs/{job_id}/progress")
async def job_progress(request: Request, job_id: str, body: ProgressUpdate) -> dict[str, Any]:
    settings = _settings(request)
    supplied = request.headers.get("X-Worker-Token", "")
    if not settings.recap_worker_token or supplied != settings.recap_worker_token:
        raise HTTPException(status_code=401, detail="Invalid worker token")
    job = await _store(request).update_progress(
        job_id,
        status=body.status,
        progress=body.progress,
        result=body.result,
        error=body.error,
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    logger.info(
        "recap_progress",
        job_id=job_id,
        status=body.status,
        progress=body.progress,
        source=job.source_id,
    )
    return {"data": job.model_dump(mode="json")}


@router.get("/jobs/{job_id}/video")
async def job_video(request: Request, job_id: str) -> StreamingResponse:
    settings = _settings(request)
    job = await _store(request).get_job(job_id)
    if job is None or job.kind != "render" or job.status != "done":
        raise HTTPException(status_code=404, detail="Video not found")
    video = (job.result or {}).get("video") or {}
    url = video.get("url")
    if not url:
        raise HTTPException(status_code=404, detail="Video file is missing")
    client: httpx.AsyncClient = request.app.state.http_client
    request_headers = {"Authorization": f"Bearer {settings.blob_read_write_token}"}
    try:
        upstream = await client.send(
            client.build_request("GET", url, headers=request_headers),
            stream=True,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Video storage is unreachable") from exc
    if upstream.status_code != 200:
        await upstream.aclose()
        raise HTTPException(status_code=404, detail="Video file is missing")

    async def stream() -> AsyncIterator[bytes]:
        try:
            async for chunk in upstream.aiter_bytes():
                yield chunk
        finally:
            await upstream.aclose()

    return StreamingResponse(
        stream(),
        status_code=200,
        media_type="video/mp4",
        headers={
            "Content-Disposition": f'attachment; filename="nano-recap-{job.id[:8]}.mp4"',
            "Cache-Control": "private, max-age=60",
        },
    )
