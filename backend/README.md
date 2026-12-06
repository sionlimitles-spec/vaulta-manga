# Vaulta Backend

API async untuk metadata manga dan pembaca halaman dari beberapa sumber. Dibangun dengan FastAPI, httpx, Redis, dan Pydantic v2.

## Arsitektur singkat

- `app/main.py` membuat aplikasi, middleware keamanan, dan registry adapter saat startup.
- `app/sources/registry.py` menyimpan `dict[source_id, adapter_instance]`.
- `app/sources/service.py` menjalankan operasi, fallback pencarian, cache, dan laporan kesehatan.
- `app/sources/adapters/` berisi lima adapter: MangaDex, Nyora, Consumet, Komiku, WestManga.
- `app/sources/cache.py` menyimpan response di Redis dengan key `src:{source}:{operation}:{hash}`.
- `app/sources/rate_limit.py` memakai token bucket Redis yang dipakai bersama. Bila Redis gagal, limiter turun ke bucket lokal (fail-open).
- `app/api/errors.py` mengubah semua error menjadi `application/problem+json`.

Setiap response sukses memakai envelope `data` + `meta`:

```json
{
  "data": {},
  "meta": {
    "request_id": "…",
    "requested_source": "mangadex",
    "resolved_source": "nyora",
    "attempts": [{ "source": "mangadex", "outcome": "error", "detail": "timeout" }],
    "fallback_used": true,
    "cache_hit": false
  }
}
```

`requested_source` adalah sumber pada URL. `resolved_source` adalah adapter yang benar-benar menjawab. Fallback hanya berlaku untuk pencarian. Detail dan pages tidak menebak ID lintas sumber.

## Kebutuhan

- Python 3.11 sampai 3.12 (deployment memakai 3.12).
- Redis 7 (opsional untuk lokal, wajib untuk cache dan rate limit bersama).
- Node.js hanya diperlukan untuk frontend di root proyek.

## Instalasi

```bash
cd backend
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env
```

Jalankan layanan pendukung (Redis dan Consumet) bila diperlukan:

```bash
docker compose up -d redis consumet
```

Jalankan API:

```bash
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Dokumentasi interaktif tersedia di `http://127.0.0.1:8000/docs`, ReDoc di `/redoc`, dan skema mentah di `/openapi.json`.

## Konfigurasi

Semua nilai dibaca dari environment atau file `.env`. Lihat `.env.example` untuk daftar lengkap.

| Variabel | Default | Keterangan |
| --- | --- | --- |
| `REDIS_URL` | `redis://127.0.0.1:6379/0` | Redis untuk cache dan token bucket. Bila gagal, cache dan limiter fail-open. |
| `MANGADEX_BASE_URL` | `https://api.mangadex.org` | Base URL MangaDex. |
| `NYORA_BASE_URL` | kosong | Base URL Nyora helper. Tanpa nilai ini adapter Nyora terdaftar tetapi `down`. |
| `NYORA_UPSTREAM_ALLOWLIST` | `komiku,westmanga` | Upstream Nyora yang boleh dipakai. |
| `CONSUMET_BASE_URL` | kosong | Base URL Consumet self-hosted. Tanpa nilai ini adapter `down`. |
| `CONSUMET_PROVIDER_ALLOWLIST` | `mangapill,mangahere,asurascans` | Provider Consumet yang diizinkan. |
| `KOMIKU_BASE_URL` | `https://komiku.org` | Origin Komiku untuk scraper. |
| `WESTMANGA_BASE_URL` | kosong | Origin WestManga. Default kosong karena selector belum diverifikasi live. |
| `FALLBACK_CHAIN` | `mangadex,nyora,consumet,komiku,westmanga` | Urutan fallback pencarian. |
| `CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Origin tambahan yang diizinkan. |
| `NVIDIA_API_KEY` | kosong | Disimpan untuk integrasi opsional, tidak dipakai untuk memanggil sumber. |
| `CACHE_SEARCH_TTL` | `300` | TTL cache pencarian (detik). |
| `CACHE_DETAIL_TTL` | `600` | TTL cache detail (detik). |
| `CACHE_PAGES_TTL` | `60` | TTL cache pages (detik). |
| `CACHE_HEALTH_TTL` | `15` | TTL cache health (detik). |
| `CACHE_ERROR_TTL` | `5` | TTL cache error negatif (detik). |
| `MANGADEX_RATE_PER_SECOND` | `5` | Batas laju MangaDex. |
| `NYORA_RATE_PER_SECOND` | `2` | Batas laju Nyora. |
| `CONSUMET_RATE_PER_SECOND` | `1` | Batas laju Consumet. |
| `LOCAL_RATE_PER_SECOND` | `0.5` | Batas laju scraper lokal. |
| `HTTP_TIMEOUT_SECONDS` | `8` | Timeout per request. |
| `REQUEST_BUDGET_SECONDS` | `20` | Anggaran waktu total per operasi. |
| `HTTP_MAX_RETRIES` | `2` | Jumlah retry untuk 429/5xx dan gangguan jaringan. |
| `RETRY_BACKOFF_SECONDS` | `0.25` | Backoff eksponensial dasar. |
| `MAX_RETRY_AFTER_SECONDS` | `2` | Batas atas nilai `Retry-After`. |

URL sumber hanya menerima skema `http` atau `https` dan menolak kredensial yang tertanam (`user:password@host`). Nilai ini divalidasi oleh Pydantic saat startup.

## Endpoint

### Daftar sumber

```bash
curl -fsS http://127.0.0.1:8000/sources | jq
```

Setiap item berisi `id`, `name`, `languages`, `experimental`, `enabled`, `attribution`, dan `health` (null pada endpoint ini).

### Kesehatan sumber

```bash
curl -fsS http://127.0.0.1:8000/sources/health | jq
```

Status keseluruhan `healthy`, `degraded`, atau `down`. Sumber yang belum dikonfigurasi dilaporkan `down` tanpa membuat aplikasi gagal.

### Pencarian

```bash
curl -fsS \
  "http://127.0.0.1:8000/sources/mangadex/search?q=Frieren&lang=id&page=1&limit=20" | jq
```

Fallback berjalan otomatis. Contoh hasil dengan fallback:

```json
{
  "data": { "items": [], "page": 1, "limit": 20, "total": 0, "has_next": false },
  "meta": {
    "requested_source": "mangadex",
    "resolved_source": "nyora",
    "attempts": [
      { "source": "mangadex", "outcome": "empty" },
      { "source": "nyora", "outcome": "success" }
    ],
    "fallback_used": true
  }
}
```

Gunakan `id` dari item hasil pencarian sebagai `manga_id` pada langkah berikutnya. Untuk MangaDex nilai ini UUID; untuk sumber lain nilai ini adalah token opaque URL-safe.

### Detail manga

```bash
curl -fsS \
  "http://127.0.0.1:8000/sources/mangadex/manga/11111111-1111-1111-1111-111111111111?lang=id&chapter_page=1&chapter_limit=100&chapter_order=asc" | jq
```

Parameter opsional: `lang`, `chapter_page`, `chapter_limit` (maksimal 100), `chapter_order` (`asc` atau `desc`). Response berisi `chapters` dan `chapter_pagination`.

### Halaman chapter

```bash
curl -fsS \
  "http://127.0.0.1:8000/sources/mangadex/chapters/22222222-2222-2222-2222-222222222222/pages" | jq
```

Setiap `PageImage` berisi `index`, `url`, `width`, `height`, dan `headers`. Hanya header `Referer` dan `User-Agent` yang diteruskan; `Cookie` dan `Authorization` selalu dibuang.

### Dokumentasi

```bash
curl -fsS http://127.0.0.1:8000/openapi.json | jq
curl -fsS http://127.0.0.1:8000/docs
curl -fsS http://127.0.0.1:8000/redoc
```

## Format error

Semua error memakai `application/problem+json`:

```json
{
  "type": "about:blank",
  "title": "Upstream timeout",
  "status": 504,
  "detail": "MangaDex request timed out",
  "instance": "/sources/mangadex/search",
  "code": "timeout",
  "request_id": "…",
  "attempts": [],
  "fallback_used": false
}
```

Kode status yang dipakai: `404` sumber atau resource tidak ditemukan, `422` validasi parameter, `502` error upstream, `503` sumber tidak tersedia, `504` timeout. Error tak terduga menjadi `500` tanpa membocorkan detail internal.

## Adapter

### MangaDex

Sumber utama. Mendukung bahasa `id` dan `en`, rating `safe` dan `suggestive`. Endpoint upstream: `/manga`, `/manga/{id}`, `/manga/{id}/feed`, dan `/at-home/server/{chapter}`. Wajib menampilkan atribusi `Powered by MangaDex` di UI dan tidak memasang iklan berbayar pada halaman yang menampilkan data MangaDex.

### Nyora

Memakai `AsyncNyora` dari paket `nyora==2.1.4` dan helper eksternal pada `NYORA_BASE_URL`. Hanya sumber bahasa Indonesia yang lolos filter. Upstream dibatasi oleh `NYORA_UPSTREAM_ALLOWLIST`. Bila helper tidak tersedia, adapter tetap terdaftar tetapi `down`.

### Consumet

Memakai microservice Consumet pada `CONSUMET_BASE_URL`. Provider dibatasi oleh `CONSUMET_PROVIDER_ALLOWLIST`. ID manga dan chapter dibungkus token opaque agar karakter `/` tidak merusak route. Bila URL kosong, adapter `down`.

### Komiku dan WestManga

Scraper HTML dengan BeautifulSoup dan selector YAML di `app/sources/selectors/`. Keduanya ditandai `experimental` karena markup situs dapat berubah. WestManga default nonaktif (`WESTMANGA_BASE_URL` kosong) sampai selector diverifikasi terhadap situs live.

## Menambah sumber baru

1. Buat kelas turunan `SourceAdapter` di `app/sources/adapters/`. Implementasikan `configured`, `search`, `get_manga`, `get_pages`, dan `healthcheck`.
2. Gunakan `SourceHttpClient` untuk semua HTTP keluar agar rate limit, retry, timeout, dan logging konsisten.
3. Bungkus ID yang tidak aman untuk URL dengan `encode_opaque` dan baca kembali dengan `decode_opaque`.
4. Untuk scraper, tambahkan file selector YAML dan turunkan `HtmlSourceAdapter`.
5. Daftarkan adapter pada `build_registry` di `app/main.py`.
6. Tambahkan test unit dengan mock. Jangan memanggil API asli di test.
7. Perbarui `FALLBACK_CHAIN` bila sumber boleh dipakai untuk fallback pencarian.

## Cache dan rate limit

- Key cache: `src:{source_id}:{operation}:{sha256(params)}`.
- Response yang di-cache adalah response adapter aktual, bukan hasil fallback.
- Error upstream di-cache singkat (5 detik) untuk menahan badai request.
- Token bucket Redis dipakai bersama oleh semua instance. Bila Redis gagal, limiter memakai bucket lokal per proses.
- Cache dan limiter tidak pernah membuat request gagal hanya karena Redis bermasalah.

## Testing

```bash
.venv/bin/ruff check app tests
.venv/bin/mypy app
.venv/bin/pytest
```

Seluruh test memakai `respx` dan `fakeredis`. Tidak ada request jaringan nyata. `pytest-socket` memblokir socket keluar.

## Deployment

Backend dapat dijalankan sebagai proses Uvicorn biasa atau sebagai fungsi Vercel melalui `main.py` di root proyek. Vercel tidak menyediakan Redis, Nyora helper, atau Consumet sebagai proses persisten. Gunakan layanan terkelola atau host eksternal, lalu set environment variable yang sesuai.

Bila sebuah layanan pendukung tidak dikonfigurasi, adapter terkait ditandai `down` dan endpoint lain tetap berjalan.

## Atribusi dan batasan

- Tampilkan atribusi MangaDex pada UI.
- Jangan memasang iklan berbayar pada halaman yang menampilkan data MangaDex.
- Hormati ketentuan layanan setiap sumber dan batas laju yang berlaku.
- Scraper Komiku dan WestManga bersifat experimental dan dapat berhenti bekerja ketika markup berubah.
- Proyek ini tidak menyimpan atau mendistribusikan ulang konten manga.
