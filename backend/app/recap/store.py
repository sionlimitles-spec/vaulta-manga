"""Storage backends for Nano Recap jobs and settings.

RecapStore is the small interface routes depend on. PostgresStore uses a
lazy psycopg connection pool so importing this module never requires the
C extension (Termux local dev has no wheels for it). InMemoryRecapStore
backs the test suite.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any, Protocol

from app.recap.schemas import Attribution, JobView, Segment

SET_TTS_KEY = "elevenlabs_api_key"


class RecapStore(Protocol):
    async def create_job(
        self,
        *,
        kind: str,
        source_id: str,
        chapter_id: str,
        manga_title: str,
        chapter_label: str,
        direction: str,
        voice_id: str | None,
        attribution: dict[str, Any],
        payload: dict[str, Any],
    ) -> JobView: ...

    async def get_job(self, job_id: str) -> JobView | None: ...

    async def get_job_payload(self, job_id: str) -> dict[str, Any] | None: ...

    async def list_jobs(self, limit: int = 20) -> list[JobView]: ...

    async def update_progress(
        self,
        job_id: str,
        *,
        status: str,
        progress: float | None = None,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> JobView | None: ...

    async def get_setting(self, key: str) -> str | None: ...

    async def put_setting(self, key: str, value: str) -> None: ...

    async def delete_setting(self, key: str) -> None: ...

    async def close(self) -> None: ...


def _as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    parsed = json.loads(value or "{}")
    return parsed if isinstance(parsed, dict) else {}


def _view(row: dict[str, Any]) -> JobView:
    return JobView(
        id=str(row["id"]),
        kind=row["kind"],
        status=row["status"],
        progress=float(row.get("progress") or 0.0),
        source_id=row.get("source_id") or "",
        chapter_id=row.get("chapter_id") or "",
        manga_title=row.get("manga_title") or "",
        chapter_label=row.get("chapter_label") or "",
        direction=row.get("direction") or "rtl",
        voice_id=row.get("voice_id"),
        result=row.get("result"),
        error=row.get("error"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class InMemoryRecapStore:
    """Thread-safe enough for tests; not used in production."""

    def __init__(self) -> None:
        self.jobs: dict[str, JobView] = {}
        self.settings: dict[str, str] = {}

    async def create_job(
        self,
        *,
        kind: str,
        source_id: str,
        chapter_id: str,
        manga_title: str,
        chapter_label: str,
        direction: str,
        voice_id: str | None,
        attribution: dict[str, Any],
        payload: dict[str, Any],
    ) -> JobView:
        job_id = str(uuid.uuid4())
        now = datetime.now(UTC)
        job = JobView(
            id=job_id,
            kind=kind,
            status="queued",
            progress=0.0,
            source_id=source_id,
            chapter_id=chapter_id,
            manga_title=manga_title,
            chapter_label=chapter_label,
            direction=direction,
            voice_id=voice_id,
            result=None,
            error=None,
            created_at=now,
            updated_at=now,
        )
        self.jobs[job_id] = job
        # Keep payload and attribution reachable for the sandbox launcher in tests.
        self.__dict__.setdefault("payloads", {})[job_id] = {
            "payload": payload,
            "attribution": attribution,
        }
        return job

    async def get_job(self, job_id: str) -> JobView | None:
        return self.jobs.get(job_id)

    async def get_job_payload(self, job_id: str) -> dict[str, Any] | None:
        payloads = getattr(self, "payloads", {})
        record = payloads.get(job_id)
        if record is None:
            return None
        return {"payload": record["payload"], "attribution": record["attribution"]}

    async def list_jobs(self, limit: int = 20) -> list[JobView]:
        ordered = sorted(self.jobs.values(), key=lambda job: job.created_at, reverse=True)
        return ordered[:limit]

    async def update_progress(
        self,
        job_id: str,
        *,
        status: str,
        progress: float | None = None,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> JobView | None:
        job = self.jobs.get(job_id)
        if job is None:
            return None
        job.status = status
        if progress is not None:
            job.progress = progress
        elif status == "done":
            job.progress = 1.0
        if result is not None:
            job.result = result
        if error is not None:
            job.error = error
        job.updated_at = datetime.now(UTC)
        return job

    async def get_setting(self, key: str) -> str | None:
        return self.settings.get(key)

    async def put_setting(self, key: str, value: str) -> None:
        self.settings[key] = value

    async def delete_setting(self, key: str) -> None:
        self.settings.pop(key, None)

    async def close(self) -> None:
        return None


class PostgresRecapStore:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url
        self._pool: Any = None

    async def _ensure_pool(self) -> Any:
        if self._pool is None:
            import psycopg_pool

            self._pool = psycopg_pool.AsyncConnectionPool(
                self._database_url,
                min_size=1,
                max_size=4,
                open=False,
                kwargs={"autocommit": True},
            )
            await self._pool.open()
        return self._pool

    async def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        pool = await self._ensure_pool()
        async with pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(sql, params)
                row = await cur.fetchone()
                # Read the description while the cursor is still open; it is
                # reset once the pooled connection is released.
                columns = [item.name for item in cur.description] if cur.description else []
        if row is None:
            return None
        return dict(zip(columns, row, strict=True))

    async def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        pool = await self._ensure_pool()
        async with pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(sql, params)
                rows = await cur.fetchall()
                columns = [item.name for item in cur.description] if cur.description else []
        if not rows:
            return []
        return [dict(zip(columns, row, strict=True)) for row in rows]

    async def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        pool = await self._ensure_pool()
        async with pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(sql, params)

    async def create_job(
        self,
        *,
        kind: str,
        source_id: str,
        chapter_id: str,
        manga_title: str,
        chapter_label: str,
        direction: str,
        voice_id: str | None,
        attribution: dict[str, Any],
        payload: dict[str, Any],
    ) -> JobView:
        row = await self._fetchone(
            """
            insert into recap_jobs
                (kind, source_id, chapter_id, manga_title, chapter_label, direction,
                 voice_id, attribution, payload)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            returning id, kind, status, progress, source_id, chapter_id, manga_title, chapter_label,
                      direction, voice_id, result, error, created_at, updated_at
            """,
            (
                kind,
                source_id,
                chapter_id,
                manga_title,
                chapter_label,
                direction,
                voice_id,
                json.dumps(attribution),
                json.dumps(payload),
            ),
        )
        if row is None:
            raise RuntimeError("Failed to insert recap job")
        return _view(row)

    async def get_job(self, job_id: str) -> JobView | None:
        row = await self._fetchone(
            """
            select id, kind, status, progress, source_id, chapter_id, manga_title, chapter_label,
                   direction, voice_id, result, error, created_at, updated_at
            from recap_jobs where id = %s
            """,
            (job_id,),
        )
        return _view(row) if row else None

    async def get_job_payload(self, job_id: str) -> dict[str, Any] | None:
        row = await self._fetchone(
            "select payload, attribution from recap_jobs where id = %s", (job_id,)
        )
        if row is None:
            return None
        return {
            "payload": _as_dict(row["payload"]),
            "attribution": _as_dict(row["attribution"]),
        }

    async def list_jobs(self, limit: int = 20) -> list[JobView]:
        rows = await self._fetchall(
            """
            select id, kind, status, progress, source_id, chapter_id, manga_title, chapter_label,
                   direction, voice_id, result, error, created_at, updated_at
            from recap_jobs order by created_at desc limit %s
            """,
            (limit,),
        )
        return [_view(row) for row in rows]

    async def update_progress(
        self,
        job_id: str,
        *,
        status: str,
        progress: float | None = None,
        result: dict[str, Any] | None = None,
        error: str | None = None,
    ) -> JobView | None:
        row = await self._fetchone(
            """
            update recap_jobs set
                status = %s,
                progress = coalesce(%s, case when %s = 'done' then 1.0 else progress end),
                result = coalesce(%s, result),
                error = coalesce(%s, error),
                updated_at = now()
            where id = %s
            returning id, kind, status, progress, source_id, chapter_id, manga_title, chapter_label,
                      direction, voice_id, result, error, created_at, updated_at
            """,
            (status, progress, status, json.dumps(result) if result is not None else None,
             error, job_id),
        )
        return _view(row) if row else None

    async def get_setting(self, key: str) -> str | None:
        row = await self._fetchone("select value from recap_settings where key = %s", (key,))
        return row["value"] if row else None

    async def put_setting(self, key: str, value: str) -> None:
        await self._execute(
            """
            insert into recap_settings (key, value) values (%s, %s)
            on conflict (key) do update set value = excluded.value, updated_at = now()
            """,
            (key, value),
        )

    async def delete_setting(self, key: str) -> None:
        await self._execute("delete from recap_settings where key = %s", (key,))

    async def close(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None


def ordered_panels(
    panels: list[dict[str, Any]], direction: str
) -> list[dict[str, Any]]:
    """Flatten panels and crops into reading order (pages in order, crops top
    to bottom, then left-to-right or right-to-left per direction)."""
    ordered: list[dict[str, Any]] = []
    for panel in panels:
        crops = sorted(
            panel.get("crops", []),
            key=lambda box: (
                box.get("y", 0.0),
                -box.get("x", 0.0) if direction == "rtl" else box.get("x", 0.0),
            ),
        )
        for position, box in enumerate(crops):
            ordered.append(
                {
                    "page_index": panel.get("page_index", 0),
                    "image_url": panel.get("image_url", ""),
                    "image_headers": panel.get("image_headers", {}),
                    "crop": box,
                    "panel_key": f"p{panel.get('page_index', 0)}c{position}",
                }
            )
    return ordered


def segments_to_plain(segments: list[Segment]) -> list[dict[str, Any]]:
    return [
        {"index": segment.index, "narration": segment.narration, "panel": segment.panel}
        for segment in segments
    ]


def attribution_dict(attribution: Attribution) -> dict[str, Any]:
    return attribution.model_dump()
