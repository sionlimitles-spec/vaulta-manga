"""Launches recap jobs inside a Vercel Sandbox built from a prepared snapshot.

The sandbox image (see README) contains ffmpeg, tesseract and fonts. The API
writes the worker script and the job payload into the sandbox, then starts
the worker as a detached command; the HTTP request returns immediately and
the worker reports progress back through the progress endpoint.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from app.config import Settings
from app.logging import get_logger
from app.recap.schemas import JobView

logger = get_logger(__name__)

WORKER_PATH = "/opt/recap/worker.py"
JOB_PATH = "/opt/recap/job.json"


class SandboxLaunchError(RuntimeError):
    pass


def build_worker_env(
    job: JobView,
    settings: Settings,
    api_base: str,
    *,
    elevenlabs_key: str | None = None,
) -> dict[str, str]:
    env = {
        "JOB_ID": job.id,
        "JOB_KIND": job.kind,
        "API_BASE": api_base.rstrip("/"),
        "WORKER_TOKEN": settings.recap_worker_token,
        "BLOB_READ_WRITE_TOKEN": settings.blob_read_write_token,
        "GEMINI_MODEL": settings.gemini_model,
        "VIDEO_WIDTH": str(settings.recap_video_width),
        "VIDEO_HEIGHT": str(settings.recap_video_height),
    }
    if job.kind == "ocr":
        env["GEMINI_API_KEY"] = settings.gemini_api_key
    if elevenlabs_key:
        env["ELEVENLABS_API_KEY"] = elevenlabs_key
    return env


async def launch(
    job: JobView,
    payload: dict[str, Any],
    settings: Settings,
    api_base: str,
    *,
    elevenlabs_key: str | None = None,
) -> None:
    """Start the detached worker for this job. Returns after the command is
    running; the sandbox keeps executing beyond this function's lifetime."""
    if not settings.recap_sandbox_snapshot:
        raise SandboxLaunchError("RECAP_SANDBOX_SNAPSHOT is not configured")
    if not settings.recap_worker_token:
        raise SandboxLaunchError("RECAP_WORKER_TOKEN is not configured")
    try:
        from vercel import sandbox as vsandbox
        from vercel.sandbox import SnapshotSource
    except ImportError as exc:  # pragma: no cover - Termux local only
        raise SandboxLaunchError("vercel-sandbox package is not installed") from exc

    worker_src = (Path(__file__).with_name("worker.py")).read_text(encoding="utf-8")
    job_document = json.dumps(
        {
            "job_id": job.id,
            "kind": job.kind,
            "manga_title": job.manga_title,
            "chapter_label": job.chapter_label,
            "direction": job.direction,
            **payload,
        }
    )
    env = build_worker_env(job, settings, api_base, elevenlabs_key=elevenlabs_key)
    name = f"recap-{job.id[:8]}-{int(time.time()) % 100000}"
    try:
        box = await vsandbox.create_sandbox(
            name=name,
            source=SnapshotSource(snapshot_id=settings.recap_sandbox_snapshot),
            execution_time_limit=settings.recap_sandbox_timeout_seconds,
            env={},
        )
    except Exception as exc:  # pragma: no cover - depends on live API
        logger.error(
            "recap_sandbox_create_failed",
            job_id=job.id,
            error_type=type(exc).__name__,
            error=str(exc)[:400],
        )
        raise SandboxLaunchError(f"Sandbox creation failed: {exc}") from exc
    try:
        await box.fs.write_text(WORKER_PATH, worker_src)
        await box.fs.write_text(JOB_PATH, job_document)
        await box.create_command("python3", [WORKER_PATH], env=env)
    except Exception as exc:  # pragma: no cover - depends on live API
        logger.error(
            "recap_worker_start_failed",
            job_id=job.id,
            error_type=type(exc).__name__,
            error=str(exc)[:400],
        )
        try:
            await box.stop()
        except Exception as stop_exc:  # pragma: no cover - best effort cleanup
            logger.warning("recap_sandbox_stop_failed", error_type=type(stop_exc).__name__)
        raise SandboxLaunchError(f"Worker start failed: {exc}") from exc
    logger.info("recap_worker_started", job_id=job.id, kind=job.kind, sandbox=name)
