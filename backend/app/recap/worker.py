#!/usr/bin/env python3
"""Nano Recap worker. Runs inside a Vercel Sandbox; stdlib only.

Inputs:
  /opt/recap/job.json  payload written by the API before launch
  env: JOB_ID, JOB_KIND (ocr|render), API_BASE, WORKER_TOKEN,
       BLOB_READ_WRITE_TOKEN, GEMINI_API_KEY (ocr), GEMINI_MODEL,
       ELEVENLABS_API_KEY (render), VIDEO_WIDTH, VIDEO_HEIGHT

Reports progress via POST {API_BASE}recap/jobs/{JOB_ID}/progress
using the X-Worker-Token header. The final video is uploaded directly to
Vercel Blob (private) and only its pathname is reported back.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.request
from typing import Any, cast

WORK = pathlib.Path("/tmp/recap-work")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BLOB_API = "https://blob.vercel-storage.com"
IMAGE_MAX_BYTES = 40_000_000
VIDEO_MAX_BYTES = 500_000_000

JOB_ID = os.environ.get("JOB_ID", "")
JOB_KIND = os.environ.get("JOB_KIND", "ocr")
API_BASE = os.environ.get("API_BASE", "").rstrip("/")
WORKER_TOKEN = os.environ.get("WORKER_TOKEN", "")
BLOB_TOKEN = os.environ.get("BLOB_READ_WRITE_TOKEN", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
ELEVENLABS_KEY = os.environ.get("ELEVENLABS_API_KEY", "")
VIDEO_W = int(os.environ.get("VIDEO_WIDTH", "1080"))
VIDEO_H = int(os.environ.get("VIDEO_HEIGHT", "1920"))


def http_request(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 60.0,
) -> tuple[int, bytes, dict[str, str]]:
    request = urllib.request.Request(url, data=body, method=method)
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = response.read(VIDEO_MAX_BYTES)
        return response.status, data, dict(response.headers)


def request_with_retries(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 60.0,
    attempts: int = 3,
) -> tuple[int, bytes, dict[str, str]]:
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            return http_request(url, method=method, body=body, headers=headers, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code in {429} or exc.code >= 500:
                retry_after = float(exc.headers.get("Retry-After", "2") or 2)
                time.sleep(min(retry_after, 10.0))
                last_error = exc
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            time.sleep(1.0 + attempt)
    raise RuntimeError(f"Request failed after {attempts} attempts: {url} ({last_error})")


def post_progress(
    status: str,
    progress: float | None = None,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    if not API_BASE or not JOB_ID:
        return
    body: dict[str, Any] = {"status": status}
    if progress is not None:
        body["progress"] = round(min(max(progress, 0.0), 1.0), 4)
    if result is not None:
        body["result"] = result
    if error is not None:
        body["error"] = error[:1500]
    payload = json.dumps(body).encode("utf-8")
    try:
        request_with_retries(
            f"{API_BASE}/recap/jobs/{JOB_ID}/progress",
            method="POST",
            body=payload,
            headers={
                "Content-Type": "application/json",
                "X-Worker-Token": WORKER_TOKEN,
            },
            timeout=30.0,
        )
    except RuntimeError as exc:
        print(f"progress post failed: {exc}", file=sys.stderr)


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if result.returncode != 0:
        tail = (result.stderr or result.stdout or "")[-800:]
        raise RuntimeError(f"command failed: {' '.join(cmd[:4])}: {tail}")
    return result


def download_image(url: str, headers: dict[str, str], dest: pathlib.Path) -> None:
    request_headers = {"User-Agent": "NanoRecap/0.1"}
    for key, value in (headers or {}).items():
        request_headers[key.capitalize()] = value
    status, data, _ = request_with_retries(url, headers=request_headers, timeout=60.0)
    if status != 200 or len(data) > IMAGE_MAX_BYTES or not data:
        raise RuntimeError(f"Failed to download image ({status}, {len(data)} bytes)")
    dest.write_bytes(data)


def pixel_size(path: pathlib.Path) -> tuple[int, int]:
    result = run([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "csv=s=x:p=0", str(path),
    ])
    width, height = result.stdout.strip().split("x")
    return int(width), int(height)


def crop_image(src: pathlib.Path, box: dict[str, Any], dest: pathlib.Path) -> None:
    width, height = pixel_size(src)
    x = round(box["x"] * width)
    y = round(box["y"] * height)
    w = max(16, round(box["w"] * width))
    h = max(16, round(box["h"] * height))
    w = min(w, width - x)
    h = min(h, height - y)
    run([
        "ffmpeg", "-y", "-i", str(src),
        "-vf", f"crop={w}:{h}:{x}:{y}", str(dest),
    ])


def ocr_image(path: pathlib.Path) -> str:
    stem = path.with_suffix("")
    for languages in ("eng+ind", "ind", "eng"):
        result = subprocess.run(
            ["tesseract", str(path), str(stem), "-l", languages, "--psm", "6"],
            capture_output=True, text=True, timeout=300,
        )
        text_file = stem.with_suffix(".txt")
        if result.returncode == 0 and text_file.exists():
            text = text_file.read_text(encoding="utf-8", errors="replace").strip()
            if text:
                return text
    return ""


def gemini_summarize(blocks: list[str]) -> list[dict[str, Any]]:
    system = (
        "Kamu editor recap manga. Ubah dialog tiap adegan menjadi satu narasi "
        "recap bahasa Indonesia yang ringkas (1-2 kalimat per adegan), gaya "
        "bercerita untuk video. Gunakan hanya informasi dari dialog. Kembalikan "
        "HANYA JSON array; setiap objek berisi key \"panel\" (int, nomor adegan "
        "sesuai urutan input) dan \"narration\" (string). Jumlah objek harus "
        "sama dengan jumlah adegan input."
    )
    numbered = "\n\n".join(f"Adegan {index}:\n{block}" for index, block in enumerate(blocks))
    body = json.dumps({
        "model": GEMINI_MODEL,
        "temperature": 0.4,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": numbered},
        ],
    }).encode("utf-8")
    status, data, _ = request_with_retries(
        f"{os.environ.get('GEMINI_BASE', 'https://generativelanguage.googleapis.com/v1beta/openai')}/chat/completions",
        method="POST",
        body=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {GEMINI_API_KEY}",
        },
        timeout=180.0,
    )
    if status != 200:
        raise RuntimeError(f"Gemini request failed ({status}): {data[:300]!r}")
    payload = json.loads(data.decode("utf-8"))
    content = payload["choices"][0]["message"]["content"]
    start = content.find("[")
    end = content.rfind("]")
    if start == -1 or end == -1:
        raise RuntimeError("Gemini response did not contain a JSON array")
    segments = json.loads(content[start : end + 1])
    if not isinstance(segments, list) or len(segments) != len(blocks):
        raise RuntimeError(
            f"Gemini returned {len(segments) if isinstance(segments, list) else 'invalid'} "
            f"segments for {len(blocks)} panels"
        )
    normalized = []
    for index, item in enumerate(segments):
        narration = str(item.get("narration", "")).strip() if isinstance(item, dict) else ""
        if not narration:
            narration = f"Adegan {index + 1}."
        normalized.append({"index": index, "narration": narration[:2000], "panel": index})
    return normalized


def text_to_speech(text: str, voice_id: str, dest: pathlib.Path) -> None:
    body = json.dumps({
        "text": text,
        "model_id": "eleven_multilingual_v2",
    }).encode("utf-8")
    status, data, response_headers = request_with_retries(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
        method="POST",
        body=body,
        headers={
            "Content-Type": "application/json",
            "xi-api-key": ELEVENLABS_KEY,
            "Accept": "audio/mpeg",
        },
        timeout=120.0,
    )
    if status != 200 or not data:
        raise RuntimeError(f"ElevenLabs TTS failed ({status}): {data[:200]!r}")
    dest.write_bytes(data)


def audio_duration(path: pathlib.Path) -> float:
    result = run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", str(path),
    ])
    return max(float(result.stdout.strip()), 1.0)


def footer_filter() -> str:
    footer = WORK / "footer.txt"
    footer.write_text(
        "Nano Recap - fan-made recap dari materi berhak cipta",
        encoding="utf-8",
    )
    return (
        f"scale=w={VIDEO_W}:h={VIDEO_H}:force_original_aspect_ratio=decrease,"
        f"pad={VIDEO_W}:{VIDEO_H}:(ow-iw)/2:(oh-ih)/2:color=black,"
        "drawtext=fontfile=" + FONT + ":textfile=" + str(footer) +
        ":fontcolor=white@0.75:fontsize=30:box=1:boxcolor=black@0.55:boxborderw=10:"
        "x=(w-text_w)/2:y=h-64,format=yuv420p"
    )


def build_segment(panel_png: pathlib.Path, audio: pathlib.Path, dest: pathlib.Path) -> None:
    duration = audio_duration(audio)
    run([
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(panel_png),
        "-i", str(audio),
        "-vf", footer_filter(),
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-tune", "stillimage",
        "-c:a", "aac", "-b:a", "160k",
        "-t", f"{duration:.3f}",
        "-r", "24", str(dest),
    ])


def textfile(path: pathlib.Path, content: str) -> str:
    path.write_text(content, encoding="utf-8")
    return str(path)


def build_outro(payload: dict[str, Any], dest: pathlib.Path) -> None:
    title = textfile(WORK / "outro-title.txt", "Nano Recap")
    work = textfile(
        WORK / "outro-work.txt",
        f"{payload.get('manga_title', '')} {payload.get('chapter_label', '')}".strip() or "Recap",
    )
    attribution = payload.get("attribution", {}) or {}
    source_line = f"Sumber: {attribution.get('source_name', '')}".strip()
    if attribution.get("manga_url"):
        source_line = f"{source_line}  {attribution['manga_url']}".strip()
    source = textfile(WORK / "outro-source.txt", source_line or "Sumber komik berhak cipta")
    disclaimer = textfile(
        WORK / "outro-disclaimer.txt",
        "Video recap fan-made dari materi berhak cipta milik pemiliknya.",
    )
    risk = textfile(
        WORK / "outro-risk.txt",
        "Risiko pelanggaran hak cipta dan takedown platform ditanggung pengunggah.",
    )
    def card_line(path: str, size: int, opacity: float, offset: str) -> str:
        return (
            "drawtext=fontfile=" + FONT
            + f":textfile={path}:fontsize={size}:fontcolor=white@{opacity}"
            + f":x=(w-text_w)/2:y={offset}"
        )

    filters = [
        card_line(title, 110, 1.0, "h*0.30"),
        card_line(work, 48, 0.9, "h*0.30+150"),
        card_line(source, 40, 0.8, "h*0.30+260"),
        card_line(disclaimer, 36, 0.7, "h*0.72"),
        card_line(risk, 32, 0.6, "h*0.72+70"),
    ]
    vf = vf_build(filters)
    run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c=0x181310:s={VIDEO_W}x{VIDEO_H}:d=5",
        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest", str(dest),
    ])


def vf_build(filters: list[str]) -> str:
    return ",".join(filters) + f",scale=w={VIDEO_W}:h={VIDEO_H},format=yuv420p"


def concat_segments(parts: list[pathlib.Path], dest: pathlib.Path) -> None:
    list_file = WORK / "concat.txt"
    list_file.write_text(
        "".join(f"file '{part}'\n" for part in parts), encoding="utf-8"
    )
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-c", "copy", "-movflags", "+faststart", str(dest),
    ])


def upload_blob(pathname: str, path: pathlib.Path, content_type: str) -> dict[str, Any]:
    status, data, _ = request_with_retries(
        f"{BLOB_API}/{pathname}",
        method="PUT",
        body=path.read_bytes(),
        headers={
            "Authorization": f"Bearer {BLOB_TOKEN}",
            "x-api-version": "2",
            "x-vercel-blob-access": "private",
            "x-vercel-blob-content-type": content_type,
        },
        timeout=600.0,
        attempts=2,
    )
    if status != 200:
        raise RuntimeError(f"Blob upload failed ({status}): {data[:300]!r}")
    return cast("dict[str, Any]", json.loads(data.decode("utf-8")))


def prepare_panel_crops(panels: list[dict[str, Any]], cache: dict[str, pathlib.Path]) -> list[str]:
    keys: list[str] = []
    for position, panel in enumerate(panels):
        page_index = panel.get("page_index", position)
        crop = panel.get("crop", {})
        key = panel.get("panel_key") or f"p{page_index}c{position}"
        if key in cache:
            keys.append(key)
            continue
        src = WORK / f"page-{page_index}{pathlib.Path(panel['image_url']).suffix or '.jpg'}"
        if not src.exists():
            download_image(panel["image_url"], panel.get("image_headers", {}), src)
        cropped = WORK / f"crop-{key}.png"
        crop_image(src, crop, cropped)
        cache[key] = cropped
        keys.append(key)
    return keys


def do_ocr(payload: dict[str, Any]) -> dict[str, Any]:
    panels = payload["panels"]
    cache: dict[str, pathlib.Path] = {}
    keys = prepare_panel_crops(panels, cache)
    blocks = []
    for position, key in enumerate(keys):
        post_progress("processing", 0.05 + 0.55 * position / max(len(keys), 1))
        blocks.append(ocr_image(cache[key]) or "(tidak ada teks terbaca)")
    post_progress("processing", 0.65)
    segments = gemini_summarize(blocks)
    return {
        "segments": segments,
        "panels": panels,
        "direction": payload.get("direction", "rtl"),
        "manga_title": payload.get("manga_title", ""),
        "chapter_label": payload.get("chapter_label", ""),
    }


def do_render(payload: dict[str, Any]) -> dict[str, Any]:
    panels = payload["panels"]
    segments = payload["segments"]
    cache: dict[str, pathlib.Path] = {}
    keys = prepare_panel_crops(panels, cache)
    parts: list[pathlib.Path] = []
    for position, segment in enumerate(segments):
        post_progress("processing", 0.05 + 0.8 * position / max(len(segments), 1))
        panel_png = cache[keys[min(segment["panel"], len(keys) - 1)]]
        audio = WORK / f"seg-{position:03d}.mp3"
        text_to_speech(segment["narration"], payload["voice_id"], audio)
        part = WORK / f"seg-{position:03d}.mp4"
        build_segment(panel_png, audio, part)
        parts.append(part)
    post_progress("processing", 0.88)
    outro = WORK / "outro.mp4"
    build_outro(payload, outro)
    parts.append(outro)
    final = WORK / "final.mp4"
    concat_segments(parts, final)
    post_progress("processing", 0.94)
    blob = upload_blob(f"recap/{JOB_ID}/video.mp4", final, "video/mp4")
    return {
        "video": {
            "pathname": blob.get("pathname"),
            "url": blob.get("url"),
            "size": final.stat().st_size,
            "duration_seconds": None,
            "width": VIDEO_W,
            "height": VIDEO_H,
        },
        "segment_count": len(segments),
    }


def main() -> int:
    WORK.mkdir(parents=True, exist_ok=True)
    payload = json.loads(pathlib.Path("/opt/recap/job.json").read_text(encoding="utf-8"))
    post_progress("processing", 0.01)
    try:
        if JOB_KIND == "render":
            result = do_render(payload)
        else:
            result = do_ocr(payload)
        post_progress("done", 1.0, result=result)
        return 0
    except Exception as exc:  # noqa: BLE001 - report everything to the API
        post_progress("failed", error=f"{type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
