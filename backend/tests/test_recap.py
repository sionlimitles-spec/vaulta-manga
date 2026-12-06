"""Tests for the Nano Recap API and pipeline helpers."""

from __future__ import annotations

import importlib.util
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import respx

from app.config import Settings
from app.main import create_app
from app.recap.crypto import CryptoUnavailable, SecretCrypto
from app.recap.sandbox_client import SandboxLaunchError
from app.recap.store import InMemoryRecapStore, ordered_panels

requires_crypto = pytest.mark.skipif(
    importlib.util.find_spec("cryptography") is None,
    reason="cryptography is not installed in this environment",
)


@pytest.fixture
async def api(
    settings: Settings, fake_redis
) -> AsyncIterator[tuple[httpx.AsyncClient, Any]]:
    recap_settings = settings.model_copy(
        update={
            "recap_worker_token": "worker-secret",
            "recap_sandbox_snapshot": "snap_test",
            "gemini_api_key": "gemini-key",
            "cors_origins": "https://vaulta.test",
        }
    )
    app = create_app(recap_settings, redis_client=fake_redis)
    app.state.recap_store = InMemoryRecapStore()
    if getattr(app.state, "http_client", None) is None:
        app.state.http_client = httpx.AsyncClient(follow_redirects=False, trust_env=False)
    client = httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="https://vaulta.test",
    )
    async with client:
        yield client, app
    http_client = getattr(app.state, "http_client", None)
    if http_client is not None:
        await http_client.aclose()


def sample_panels() -> list[dict[str, Any]]:
    return [
        {
            "page_index": 0,
            "image_url": "https://images.example.test/page-1.jpg",
            "image_headers": {"Referer": "https://komiku.test/"},
            "crops": [
                {"x": 0.05, "y": 0.4, "w": 0.9, "h": 0.2},
                {"x": 0.05, "y": 0.1, "w": 0.9, "h": 0.2},
            ],
        }
    ]


async def test_status_reports_configuration(api) -> None:
    client, _ = api
    response = await client.get("/recap/status")
    assert response.status_code == 200
    assert response.json()["data"] == {
        "tts_configured": False,
        "gemini_configured": True,
        "sandbox_configured": True,
    }


@requires_crypto
async def test_tts_key_roundtrip_stores_ciphertext_never_plaintext(api) -> None:
    client, app = api
    saved = await client.put("/recap/tts-key", json={"api_key": "sk-eleven-123"})
    assert saved.status_code == 204
    stored = await app.state.recap_store.get_setting("elevenlabs_api_key")
    assert stored is not None
    assert "sk-eleven-123" not in stored
    status = (await client.get("/recap/status")).json()
    assert status["data"]["tts_configured"] is True
    deleted = await client.delete("/recap/tts-key")
    assert deleted.status_code == 204
    assert (await client.get("/recap/status")).json()["data"]["tts_configured"] is False


async def test_voices_requires_configured_key(api) -> None:
    client, _ = api
    response = await client.get("/recap/voices")
    assert response.status_code == 409


@requires_crypto
@respx.mock(assert_all_called=False, assert_all_mocked=False)
async def test_voices_shapes_elevenlabs_response(api, mocked_routes) -> None:
    client, _ = api
    await client.put("/recap/tts-key", json={"api_key": "sk-eleven-123"})
    route = mocked_routes.get("https://api.elevenlabs.io/v1/voices").respond(
        json={
            "voices": [
                {
                    "voice_id": "v-1",
                    "name": "Nadia",
                    "labels": {"gender": "female", "language": "id", "use_case": "narration"},
                    "preview_url": "https://preview.test/v1.mp3",
                }
            ]
        }
    )
    response = await client.get("/recap/voices")
    assert response.status_code == 200
    voice = response.json()["data"][0]
    assert voice == {
        "id": "v-1",
        "name": "Nadia",
        "gender": "female",
        "language": "id",
        "use_case": "narration",
        "preview_url": "https://preview.test/v1.mp3",
    }
    assert route.calls.last.request.headers["xi-api-key"] == "sk-eleven-123"


async def test_ocr_job_requires_public_image_urls(api) -> None:
    client, _ = api
    panels = sample_panels()
    panels[0]["image_url"] = "http://127.0.0.1/secret.jpg"
    response = await client.post("/recap/ocr-jobs", json={"panels": panels, "source_id": "komiku"})
    assert response.status_code == 422


async def test_ocr_job_launches_sandbox_and_queues(monkeypatch, api) -> None:
    client, _ = api
    launched: dict[str, Any] = {}

    async def fake_launch(job, payload, settings, api_base, **kwargs):
        launched["job"] = job
        launched["payload"] = payload
        launched["api_base"] = api_base

    import app.recap.routes as routes

    monkeypatch.setattr(routes, "launch", fake_launch)
    response = await client.post(
        "/recap/ocr-jobs",
        json={
            "source_id": "komiku",
            "chapter_id": "ch-1",
            "lang": "id",
            "manga_title": "Fixture Manga",
            "chapter_label": "Chapter 1",
            "direction": "rtl",
            "panels": sample_panels(),
        },
    )
    assert response.status_code == 202
    job = response.json()["data"]
    assert job["status"] == "queued"
    assert job["kind"] == "ocr"
    assert launched["job"].id == job["id"]
    # rtl: crops sorted top to bottom, then right to left
    ordered = launched["payload"]["panels"]
    assert ordered[0]["crop"]["y"] == pytest.approx(0.1)
    assert ordered[1]["crop"]["y"] == pytest.approx(0.4)
    assert launched["api_base"] == "https://vaulta.test"
    assert launched["payload"]["panels"][0]["image_headers"] == {"referer": "https://komiku.test/"}


async def test_ocr_job_failure_marks_job_failed(monkeypatch, api) -> None:
    client, _ = api

    async def failing_launch(job, payload, settings, api_base, **kwargs):
        raise SandboxLaunchError("Sandbox creation failed: quota")

    import app.recap.routes as routes

    monkeypatch.setattr(routes, "launch", failing_launch)
    response = await client.post(
        "/recap/ocr-jobs",
        json={"panels": sample_panels(), "source_id": "komiku", "chapter_id": "ch-1"},
    )
    assert response.status_code == 502
    body = response.json()
    assert "quota" in body.get("detail", "")


async def test_progress_requires_worker_token(api) -> None:
    client, _ = api
    response = await client.post(
        "/recap/jobs/00000000-0000-0000-0000-000000000000/progress",
        json={"status": "processing"},
    )
    assert response.status_code == 401


async def test_progress_updates_job_state(api) -> None:
    client, app = api
    store = app.state.recap_store
    job = await store.create_job(
        kind="ocr",
        source_id="komiku",
        chapter_id="ch-1",
        manga_title="Fixture Manga",
        chapter_label="Chapter 1",
        direction="rtl",
        voice_id=None,
        attribution={},
        payload={"panels": []},
    )
    response = await client.post(
        f"/recap/jobs/{job.id}/progress",
        headers={"X-Worker-Token": "worker-secret"},
        json={
            "status": "processing",
            "progress": 0.4,
        },
    )
    assert response.status_code == 200
    done = await client.post(
        f"/recap/jobs/{job.id}/progress",
        headers={"X-Worker-Token": "worker-secret"},
        json={
            "status": "done",
            "result": {"segments": [{"index": 0, "narration": "Narasi", "panel": 0}]},
        },
    )
    assert done.status_code == 200
    final = (await client.get(f"/recap/jobs/{job.id}")).json()["data"]
    assert final["status"] == "done"
    assert final["progress"] == 1.0
    assert final["result"]["segments"][0]["narration"] == "Narasi"


async def test_render_job_requires_finished_ocr(api) -> None:
    client, app = api
    store = app.state.recap_store
    ocr = await store.create_job(
        kind="ocr",
        source_id="komiku",
        chapter_id="ch-1",
        manga_title="Fixture Manga",
        chapter_label="Chapter 1",
        direction="rtl",
        voice_id=None,
        attribution={"source_name": "Komiku"},
        payload={"panels": [{"page_index": 0, "image_url": "https://images.example.test/p.jpg",
                              "image_headers": {}, "crop": {"x": 0, "y": 0, "w": 1, "h": 1},
                              "panel_key": "p0c0"}]},
    )
    response = await client.post(
        "/recap/render-jobs",
        json={
            "ocr_job_id": ocr.id,
            "segments": [{"index": 0, "narration": "Narasi pembuka", "panel": 0}],
            "voice_id": "v-1",
        },
    )
    assert response.status_code == 409


@requires_crypto
async def test_render_job_copies_panels_and_launches(monkeypatch, api) -> None:
    client, app = api
    store = app.state.recap_store
    await client.put("/recap/tts-key", json={"api_key": "sk-eleven-123"})
    panels = [
        {"page_index": 0, "image_url": "https://images.example.test/p.jpg",
         "image_headers": {}, "crop": {"x": 0, "y": 0, "w": 1, "h": 1}, "panel_key": "p0c0"}
    ]
    ocr = await store.create_job(
        kind="ocr",
        source_id="komiku",
        chapter_id="ch-1",
        manga_title="Fixture Manga",
        chapter_label="Chapter 1",
        direction="rtl",
        voice_id=None,
        attribution={"source_name": "Komiku", "manga_url": "https://komiku.test/manga/x/"},
        payload={"panels": panels},
    )
    await store.update_progress(ocr.id, status="done", result={"segments": []})

    launched: dict[str, Any] = {}

    async def fake_launch(job, payload, settings, api_base, **kwargs):
        launched["env_keys_needed"] = kwargs.get("elevenlabs_key")
        launched["payload"] = payload

    import app.recap.routes as routes

    monkeypatch.setattr(routes, "launch", fake_launch)
    response = await client.post(
        "/recap/render-jobs",
        json={
            "ocr_job_id": ocr.id,
            "segments": [{"index": 0, "narration": "Narasi pembuka", "panel": 0}],
            "voice_id": "v-1",
            "manga_title": "Fixture Manga",
        },
    )
    assert response.status_code == 202
    job = response.json()["data"]
    assert job["kind"] == "render"
    assert job["voice_id"] == "v-1"
    assert launched["payload"]["panels"] == panels
    assert launched["payload"]["attribution"]["source_name"] == "Komiku"
    assert launched["env_keys_needed"] == "sk-eleven-123"


async def test_video_endpoint_404_without_done_render(api) -> None:
    client, app = api
    store = app.state.recap_store
    job = await store.create_job(
        kind="render",
        source_id="komiku",
        chapter_id="ch-1",
        manga_title="Fixture Manga",
        chapter_label="Chapter 1",
        direction="rtl",
        voice_id="v-1",
        attribution={},
        payload={},
    )
    response = await client.get(f"/recap/jobs/{job.id}/video")
    assert response.status_code == 404


async def test_video_streams_from_private_blob(api) -> None:
    client, app = api
    store = app.state.recap_store
    job = await store.create_job(
        kind="render",
        source_id="komiku",
        chapter_id="ch-1",
        manga_title="Fixture Manga",
        chapter_label="Chapter 1",
        direction="rtl",
        voice_id="v-1",
        attribution={},
        payload={},
    )
    await store.update_progress(
        job.id,
        status="done",
        result={"video": {"url": "https://store.private.blob.vercel-storage.com/recap/x/video.mp4",
                           "pathname": "recap/x/video.mp4", "size": 10}},
    )
    with respx.mock(assert_all_called=False, assert_all_mocked=False) as router:
        blob_url = "https://store.private.blob.vercel-storage.com/recap/x/video.mp4"
        route = router.get(blob_url).respond(
            200, content=b"MP4DATA", headers={"content-type": "video/mp4"}
        )
        response = await client.get(f"/recap/jobs/{job.id}/video")
        assert response.status_code == 200
        assert response.content == b"MP4DATA"
        assert response.headers["content-type"].startswith("video/mp4")
        assert "Bearer" in route.calls.last.request.headers["Authorization"]


def test_ordered_panels_directions() -> None:
    panels = [
        {
            "page_index": 0,
            "image_url": "https://images.example.test/p.jpg",
            "image_headers": {},
            "crops": [
                {"x": 0.6, "y": 0.2, "w": 0.3, "h": 0.1},
                {"x": 0.1, "y": 0.2, "w": 0.3, "h": 0.1},
                {"x": 0.3, "y": 0.6, "w": 0.3, "h": 0.1},
            ],
        }
    ]
    rtl = [box["crop"]["x"] for box in ordered_panels(panels, "rtl")]
    assert rtl == [pytest.approx(0.6), pytest.approx(0.1), pytest.approx(0.3)]
    ltr = [box["crop"]["x"] for box in ordered_panels(panels, "ltr")]
    assert ltr == [pytest.approx(0.1), pytest.approx(0.6), pytest.approx(0.3)]


def test_secret_crypto_roundtrip() -> None:
    try:
        crypto = SecretCrypto("i4vrzj6eELSWbnSL5wZ-fake-key-for-tests-only")
        ciphertext = crypto.encrypt("sk-eleven-123")
    except CryptoUnavailable:
        pytest.skip("cryptography is not installed in this environment")
    assert "sk-eleven-123" not in ciphertext
    assert crypto.decrypt(ciphertext) == "sk-eleven-123"


def test_gemini_summarize_parses_array(monkeypatch) -> None:
    import app.recap.worker as worker

    def fake_request(url, **kwargs):
        content = json.dumps([
            {"panel": 0, "narration": "Pertama."},
            {"panel": 1, "narration": "Kedua."},
        ])
        return 200, json.dumps(
            {"choices": [{"message": {"content": f"```json\n{content}\n```"}}]}
        ).encode(), {}

    monkeypatch.setattr(worker, "request_with_retries", fake_request)
    segments = worker.gemini_summarize(["dialog satu", "dialog dua"])
    assert [segment["narration"] for segment in segments] == ["Pertama.", "Kedua."]
    assert [segment["panel"] for segment in segments] == [0, 1]


def test_gemini_summarize_rejects_wrong_count(monkeypatch) -> None:
    import app.recap.worker as worker

    def fake_request(url, **kwargs):
        return 200, json.dumps(
            {"choices": [{"message": {"content": json.dumps([{"panel": 0, "narration": "satu"}])}}]}
        ).encode(), {}

    monkeypatch.setattr(worker, "request_with_retries", fake_request)
    with pytest.raises(RuntimeError, match="segments"):
        worker.gemini_summarize(["satu", "dua"])
