# Vaulta Backend

Backend FastAPI async untuk pencarian manga, detail chapter, daftar halaman, health sumber, dan proxy gambar opsional. Semua request upstream memakai `httpx.AsyncClient` atau `nyora.AsyncNyora`. Tidak ada client HTTP sinkron dan tidak ada dependensi pada proses worker persisten.

## Fitur

- Lima sumber: MangaDex, Nyora, Consumet self-hosted, Komiku, dan WestManga.
- Fallback lintas sumber hanya untuk search.
- Redis response cache, termasuk cache error upstream ber-TTL pendek.
- Redis Lua token bucket bersama, dengan local token bucket saat Redis tidak tersedia.
- Retry terbatas dengan backoff, jitter, `Retry-After`, timeout, dan overall budget.
- URL-safe opaque ID untuk ID native yang mengandung slash atau karakter path.
- Response envelope `data` dan `meta` dengan metadata cache serta fallback.
- Error RFC 9457 style dengan media type `application/problem+json`.
- Structured JSON logs untuk inbound, outbound, dan source operation.
- CORS allowlist, security headers, request ID, dan header gambar allowlist.
- Proxy gambar dari URL yang dihasilkan adapter, bukan URL arbitrer dari client.
- Tests menggunakan fixture, respx, fake AsyncNyora, dan fakeredis. Tests tidak mengakses sumber live.

## Persyaratan

- Python 3.11 atau lebih baru.
- Redis untuk cache dan shared rate limiter. Aplikasi tetap berjalan tanpa Redis dalam mode fail-open.
- Nyora helper dan Consumet self-hosted bersifat opsional.
- Docker dengan Compose plugin bila memakai `compose.yaml`.

## Menjalankan secara lokal

Semua perintah berikut dijalankan dari direktori `backend`.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[dev]'
cp .env.example .env
.venv/bin/uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Untuk instalasi runtime saja:

```bash
.venv/bin/python -m pip install -r requirements.txt
```

Buka:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`

## Redis dan Consumet dengan Compose

```bash
docker compose up -d redis consumet
```

Isi `.env`:

```dotenv
REDIS_URL=redis://127.0.0.1:6379/0
CONSUMET_BASE_URL=http://127.0.0.1:3000
```

Redis dipin ke tag versi spesifik. Image Consumet dipin dengan digest SHA-256 agar deployment reproducible dan tidak mengikuti tag mutable seperti `latest`. Saat memperbarui image, verifikasi digest baru dari registry dan dokumentasi resmi Consumet, lalu jalankan kembali mocked tests serta pemeriksaan kompatibilitas provider.

Nyora helper tidak disertakan dalam Compose. Jalankan helper secara terpisah sesuai dokumentasi `nyora==2.1.4`, lalu isi `NYORA_BASE_URL`. Adapter tidak pernah memakai client `Nyora` sinkron dan tidak meluncurkan helper lokal.

## Konfigurasi

Lihat `.env.example` untuk semua nilai awal.

| Variabel | Fungsi |
| --- | --- |
| `REDIS_URL` | Redis cache dan shared limiter. Gunakan `rediss://` untuk TLS bila didukung provider. |
| `MANGADEX_BASE_URL` | Default `https://api.mangadex.org`. |
| `NYORA_BASE_URL` | Wajib agar Nyora enabled. Kosong berarti registered tetapi disabled. |
| `NYORA_UPSTREAM_ALLOWLIST` | Upstream Nyora yang boleh dipakai. Hanya upstream berbahasa Indonesia yang dipilih. |
| `CONSUMET_BASE_URL` | Wajib agar Consumet enabled. Tidak ada public API default. |
| `CONSUMET_PROVIDER_ALLOWLIST` | Subset dari `mangapill,mangahere,asurascans`. |
| `KOMIKU_BASE_URL` | Base URL Komiku. |
| `WESTMANGA_BASE_URL` | Base URL WestManga. Kosong berarti disabled. |
| `FALLBACK_CHAIN` | Urutan fallback search, default `mangadex,nyora,consumet,komiku,westmanga`. |
| `CORS_ORIGINS` | Origin frontend yang diizinkan, dipisah koma. |
| `NVIDIA_API_KEY` | Disimpan kosong untuk integrasi lain. Tidak dibaca adapter dan tidak pernah diteruskan. |
| `CACHE_SEARCH_TTL` | TTL search dalam detik, default 300. |
| `CACHE_DETAIL_TTL` | TTL detail dalam detik, default 600. |
| `CACHE_PAGES_TTL` | TTL pages dalam detik, default 60. |
| `CACHE_HEALTH_TTL` | TTL health dalam detik, default 15. |
| `CACHE_ERROR_TTL` | TTL error upstream dalam detik, default 5. |
| `MANGADEX_RATE_PER_SECOND` | Default 5 request per detik. |
| `NYORA_RATE_PER_SECOND` | Default 2 request per detik. |
| `CONSUMET_RATE_PER_SECOND` | Default 1 request per detik. |
| `LOCAL_RATE_PER_SECOND` | Default 0.5 request per detik untuk Komiku dan WestManga. |
| `HTTP_TIMEOUT_SECONDS` | Timeout per HTTP request. |
| `REQUEST_BUDGET_SECONDS` | Overall budget termasuk limiter dan retry. |
| `HTTP_MAX_RETRIES` | Jumlah retry setelah request awal, maksimum 3. |
| `RETRY_BACKOFF_SECONDS` | Base exponential backoff. |
| `MAX_RETRY_AFTER_SECONDS` | Batas sleep dari `Retry-After`. |
| `IMAGE_MAX_BYTES` | Batas byte proxy gambar, default 10000000. |
| `IMAGE_TIMEOUT_SECONDS` | Timeout open dan stream gambar, default 10. |

Base URL sumber hanya menerima HTTP atau HTTPS, harus memiliki host, dan tidak boleh mengandung userinfo, query, atau fragment. Cookie, authorization, dan API key tidak diteruskan ke upstream.

## Perilaku sumber

| Source | Bahasa | Rate default | Catatan |
| --- | --- | --- | --- |
| `mangadex` | `id`, `en` | 5/s | Primary source, rating `safe` dan `suggestive`, cover serta author relationships. |
| `nyora` | `id` | 2/s | `AsyncNyora`, helper wajib dikonfigurasi, upstream allowlist dan bahasa difilter. |
| `consumet` | `id`, `en` | 1/s | Self-hosted saja, provider dibatasi allowlist. |
| `komiku` | `id` | 0.5/s | BeautifulSoup, selector YAML, experimental. |
| `westmanga` | `id` | 0.5/s | BeautifulSoup, selector YAML, experimental. |

### Fallback

Fallback hanya berlaku pada `GET /sources/{id}/search` ketika terjadi timeout, network error, HTTP 429, HTTP 5xx, parse error, source disabled, atau hasil kosong. Sumber yang tidak mendukung bahasa dilewati. HTTP 404 tidak memicu fallback.

Detail manga dan pages tidak pernah fallback ke sumber lain. ID tidak ditebak atau diterjemahkan lintas sumber. Response `meta` mencatat `requested_source`, `resolved_source`, `attempts`, `fallback_used`, dan `cache_hit`.

### Opaque ID

Consumet, Nyora, Komiku, dan WestManga mengembalikan base64url token tanpa padding. Token hanya memakai karakter `A-Z`, `a-z`, `0-9`, `_`, dan `-`, sehingga native ID yang mengandung slash aman digunakan pada path route. UUID MangaDex tetap digunakan langsung.

Client harus memperlakukan token sebagai nilai opaque dan mengembalikannya tanpa perubahan. Token bukan enkripsi. Userinfo, fragment, dan query sensitif seperti token atau API key dihapus sebelum token dibuat.

## Response umum

Response JSON selain problem details memakai envelope berikut:

```json
{
  "data": {},
  "meta": {
    "request_id": "0f1c994e71a94f4d9c4b6ee9e09f19f3",
    "requested_source": "mangadex",
    "resolved_source": "mangadex",
    "attempts": [],
    "fallback_used": false,
    "cache_hit": false
  }
}
```

## Contoh semua endpoint

Set base URL dan simpan ID dari response nyata. Jangan memakai ID contoh lintas sumber.

```bash
BASE=http://127.0.0.1:8000
```

### 1. `GET /sources`

Membaca health cache tanpa memaksa probe. `health` dapat bernilai `null` ketika cache belum terisi.

```bash
curl -sS "$BASE/sources"
```

```json
{
  "data": [
    {
      "id": "mangadex",
      "name": "MangaDex",
      "languages": ["en", "id"],
      "experimental": false,
      "enabled": true,
      "attribution": {
        "text": "Powered by MangaDex",
        "url": "https://mangadex.org"
      },
      "health": null
    }
  ],
  "meta": {
    "request_id": "request-1",
    "requested_source": null,
    "resolved_source": null,
    "attempts": [],
    "fallback_used": false,
    "cache_hit": false
  }
}
```

### 2. `GET /sources/health`

Melakukan probe semua sumber secara concurrent dan mengisi health cache selama 15 detik.

```bash
curl -sS "$BASE/sources/health"
```

```json
{
  "data": {
    "status": "degraded",
    "sources": [
      {
        "id": "mangadex",
        "name": "MangaDex",
        "languages": ["en", "id"],
        "experimental": false,
        "enabled": true,
        "attribution": {
          "text": "Powered by MangaDex",
          "url": "https://mangadex.org"
        },
        "health": {
          "status": "healthy",
          "latency_ms": 42.1,
          "checked_at": "2026-12-06T07:00:00Z",
          "reason": null
        }
      }
    ],
    "checked_at": "2026-12-06T07:00:00Z"
  },
  "meta": {
    "request_id": "request-2",
    "requested_source": null,
    "resolved_source": null,
    "attempts": [],
    "fallback_used": false,
    "cache_hit": false
  }
}
```

### 3. `GET /sources/{id}/search`

Parameter: `q` wajib, `lang=id`, `page=1`, `limit=20`.

```bash
curl -sS --get "$BASE/sources/mangadex/search" \
  --data-urlencode "q=one piece" \
  --data-urlencode "lang=id" \
  --data-urlencode "page=1" \
  --data-urlencode "limit=20"
```

```json
{
  "data": {
    "items": [
      {
        "id": "11111111-1111-1111-1111-111111111111",
        "source": "mangadex",
        "title": "One Piece",
        "alt_titles": [],
        "cover_url": "https://uploads.mangadex.org/covers/example/cover.jpg",
        "status": "ongoing",
        "tags": ["Action"],
        "description": "Example",
        "original_language": "ja"
      }
    ],
    "page": 1,
    "limit": 20,
    "total": 1,
    "has_next": false
  },
  "meta": {
    "request_id": "request-3",
    "requested_source": "mangadex",
    "resolved_source": "mangadex",
    "attempts": [{"source": "mangadex", "outcome": "success", "detail": null}],
    "fallback_used": false,
    "cache_hit": false
  }
}
```

### 4. `GET /sources/{id}/manga/{manga_id}`

Parameter: `lang=id`, `chapter_page=1`, `chapter_limit=100`, `chapter_order=asc`. Gunakan `desc` untuk urutan menurun.

```bash
MANGA_ID=11111111-1111-1111-1111-111111111111
curl -sS --get "$BASE/sources/mangadex/manga/$MANGA_ID" \
  --data-urlencode "lang=id" \
  --data-urlencode "chapter_page=1" \
  --data-urlencode "chapter_limit=100" \
  --data-urlencode "chapter_order=asc"
```

```json
{
  "data": {
    "id": "11111111-1111-1111-1111-111111111111",
    "source": "mangadex",
    "title": "One Piece",
    "alt_titles": [],
    "cover_url": "https://uploads.mangadex.org/covers/example/cover.jpg",
    "status": "ongoing",
    "tags": ["Action"],
    "description": "Example",
    "original_language": "ja",
    "chapters": [
      {
        "id": "22222222-2222-2222-2222-222222222222",
        "source": "mangadex",
        "manga_id": "11111111-1111-1111-1111-111111111111",
        "number": 1,
        "title": "Chapter 1",
        "language": "id",
        "published_at": "2024-01-02T03:04:05Z",
        "page_count": 12
      }
    ],
    "chapter_pagination": {
      "page": 1,
      "limit": 100,
      "total": 1,
      "has_next": false
    },
    "authors": ["Example Author"]
  },
  "meta": {
    "request_id": "request-4",
    "requested_source": "mangadex",
    "resolved_source": "mangadex",
    "attempts": [{"source": "mangadex", "outcome": "success", "detail": null}],
    "fallback_used": false,
    "cache_hit": false
  }
}
```

### 5. `GET /sources/{id}/chapters/{chapter_id}/pages`

Parameter `lang` bersifat opsional. `data` langsung berupa array halaman.

```bash
CHAPTER_ID=22222222-2222-2222-2222-222222222222
curl -sS "$BASE/sources/mangadex/chapters/$CHAPTER_ID/pages?lang=id"
```

```json
{
  "data": [
    {
      "index": 0,
      "url": "https://images.example/data/hash/001.jpg",
      "width": null,
      "height": null,
      "headers": {}
    }
  ],
  "meta": {
    "request_id": "request-5",
    "requested_source": "mangadex",
    "resolved_source": "mangadex",
    "attempts": [{"source": "mangadex", "outcome": "success", "detail": null}],
    "fallback_used": false,
    "cache_hit": false
  }
}
```

### 6. `GET /sources/{id}/chapters/{chapter_id}/pages/{index}/image`

Index dimulai dari 0. Server mengambil ulang pages dari adapter yang sama, memilih index, lalu mengambil URL hasil adapter. Parameter `url` dari client diabaikan dan tidak pernah digunakan sebagai tujuan request.

```bash
curl -sS -D image-headers.txt \
  "$BASE/sources/mangadex/chapters/$CHAPTER_ID/pages/0/image" \
  --output page-0.jpg
```

Contoh response headers:

```text
HTTP/1.1 200 OK
content-type: image/jpeg
cache-control: private, max-age=60
x-content-type-options: nosniff
x-request-id: request-6
```

Body berupa bytes gambar. Proxy hanya menerima JPEG, PNG, WebP, GIF, atau AVIF. SVG, HTML, credential URL, localhost, literal private IP, timeout, dan respons terlalu besar ditolak atau dibatasi. Hanya `Referer` dan `User-Agent` dari adapter yang dapat diteruskan.

### Error response

```bash
curl -sS -i "$BASE/sources/unknown/search?q=test"
```

```http
HTTP/1.1 404 Not Found
content-type: application/problem+json
```

```json
{
  "type": "about:blank",
  "title": "Resource not found",
  "status": 404,
  "detail": "Unknown source: unknown",
  "instance": "/sources/unknown/search",
  "code": "not_found",
  "request_id": "request-error-1",
  "attempts": [],
  "fallback_used": false
}
```

## Konfigurasi Vercel dan external services

Project Vercel memakai root repository dan preset FastAPI. `pyproject.toml` menunjuk `entrypoint = "main:app"`. Root `main.py` menambahkan `backend` ke `sys.path`, memuat aplikasi FastAPI, dan menyajikan hasil build Vite dari `dist` melalui `app.frontend`. Dependensi Python untuk Vercel ada di `requirements.txt` root; salinan backend tetap tersedia di `backend/requirements.txt`.

Gunakan external services yang dapat diakses melalui HTTPS atau TLS:

1. Redis managed untuk cache dan limiter bersama. Redis lokal tidak dapat dipakai oleh Vercel Functions.
2. Nyora helper eksternal bila source Nyora diperlukan. Function tidak meluncurkan Java atau helper process.
3. Consumet self-hosted eksternal bila source Consumet diperlukan.
4. Isi `CORS_ORIGINS` dengan origin frontend produksi, bukan wildcard.
5. Simpan secrets hanya pada environment variables terenkripsi. `NVIDIA_API_KEY` tidak digunakan oleh backend ini.

Setiap invocation dapat membuat HTTP client dan registry baru melalui lifespan. Resource ditutup saat shutdown. Local fallback limiter hanya berlaku per instance, sehingga Redis sangat dianjurkan untuk pembatasan global. Jangan menjalankan deploy dari test suite.

## Nano Recap

Fitur recap chapter ke video berjalan di atas endpoint `/recap/*`:

| Endpoint | Fungsi |
|---|---|
| `GET /recap/status` | Kesiapan konfigurasi (TTS, Gemini, sandbox) |
| `PUT /recap/tts-key` dan `DELETE /recap/tts-key` | Simpan atau hapus kunci ElevenLabs (terenkripsi, tidak pernah dikembalikan) |
| `GET /recap/voices` | Daftar suara ElevenLabs milik pemilik kunci |
| `POST /recap/ocr-jobs` | Buat job OCR: crop panel, tesseract, ringkas via Gemini |
| `POST /recap/render-jobs` | Buat job render: TTS per segmen, ffmpeg 1080x1920, upload Blob |
| `GET /recap/jobs` dan `GET /recap/jobs/{id}` | Daftar dan detail job untuk polling |
| `POST /recap/jobs/{id}/progress` | Callback worker, diautentikasi `X-Worker-Token` |
| `GET /recap/jobs/{id}/video` | Streaming mp4 dari Blob private |

Prinsip keamanan: URL gambar panel divalidasi (HTTPS, tanpa kredensial, tanpa host pribadi), callback worker wajib token, kunci ElevenLabs dienkripsi Fernet dengan `VAULTA_SECRET_KEY`, dan video hanya tersedia lewat proxy aplikasi. Worker tidak pernah menerima akses database; ia hanya lapor balik lewat endpoint progress.

## Menambah sumber baru

1. Buat adapter di `app/sources/adapters/` yang mengimplementasikan `SourceAdapter`.
2. Gunakan `SourceHttpClient` untuk HTTP async, limiter, retry, dan logging. Jangan membuat thread atau client sinkron.
3. Normalisasikan output ke `SearchResult`, `MangaDetail`, `Chapter`, dan `PageImage`.
4. Encode ID non-MangaDex dengan `encode_opaque`. Decode dan validasi upstream pada operasi detail/pages agar ID tidak pernah ditebak lintas sumber.
5. Filter header gambar melalui `image_headers`. Jangan meneruskan cookie atau authorization.
6. Daftarkan adapter pada `build_registry` di `app/main.py`. Tambahkan ID ke `FALLBACK_CHAIN` hanya jika search fallback memang diinginkan.
7. Untuk HTML source, gunakan `HtmlSourceAdapter` dan selector terpisah di `app/sources/selectors/`. Tandai experimental sampai selector diverifikasi berkala.
8. Tambahkan fixture dan tests respx atau fake client. Gunakan contract helpers di `tests/contract.py` dan pastikan `pytest-socket` tetap aktif.
9. Dokumentasikan konfigurasi, attribution, bahasa, dan batasan sumber.

## Tests dan pemeriksaan

```bash
.venv/bin/python -m pytest
.venv/bin/ruff check app api tests
.venv/bin/python -m mypy app api
```

`pytest-socket` memblokir network socket. Unix socket lokal diizinkan karena diperlukan event loop asyncio, bukan untuk mengakses sumber live. Semua response upstream berasal dari fixture atau mock.

## Keterbatasan dan integrasi live

- Selector Komiku dan WestManga diuji terhadap fixture HTML, bukan situs live. Struktur situs, domain, anti-bot, lazy loading, dan markup chapter dapat berubah.
- Format response provider Consumet dapat berbeda antar versi self-hosted. Tests memakai kontrak fixture yang didokumentasikan pada route provider.
- Nyora diuji dengan fake `AsyncNyora`. Helper, daftar upstream, dan ID bahasa pada instalasi live belum diverifikasi.
- MangaDex diuji dengan fixture untuk `/manga`, `/manga/{id}/feed`, `/at-home/server/{chapterId}`, dan `/ping`. Live API tidak dipanggil oleh tests.
- Belum ada pengujian live integration atau verifikasi visual seluruh gambar hasil proxy.
- Proxy memblokir localhost dan literal private IP. URL hanya berasal dari adapter, tetapi tetap pantau kualitas dan keamanan parser setiap sumber.

## Kredit MangaDex

Data MangaDex disediakan oleh [MangaDex](https://mangadex.org). UI yang menampilkan data tersebut harus mempertahankan attribution **Powered by MangaDex** yang tersedia pada `SourceInfo.attribution`.

**Jangan menampilkan paid ads pada halaman yang menampilkan data MangaDex.** Ikuti juga Terms of Service dan API guidelines MangaDex yang berlaku.
