# Vaulta

Manga reader lintas sumber dengan React, FastAPI, Redis, dan Vercel. Vaulta mencari judul, menampilkan detail dan chapter, menyediakan reader halaman, serta melaporkan kesehatan setiap adapter.

## Sumber

- MangaDex sebagai sumber utama, dengan filter bahasa Indonesia/Inggris dan rating safe/suggestive.
- Nyora melalui `AsyncNyora` dan helper eksternal.
- Consumet melalui microservice eksternal.
- Komiku dan WestManga sebagai scraper experimental dengan selector YAML.
- Redis untuk response cache dan distributed token bucket.

Pencarian memakai fallback MangaDex, Nyora, Consumet, Komiku, lalu WestManga bila sumber gagal atau tidak memberi hasil. Detail dan pages tidak memetakan ID lintas sumber secara spekulatif.

## Menjalankan secara lokal

Prasyarat: Node.js 24+, Python 3.12+, dan Redis. Redis serta Consumet opsional tersedia di `backend/compose.yaml`.

```bash
npm ci
cd backend
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
cp .env.example .env
.venv/bin/uvicorn app.main:app --reload
```

Di terminal lain dari root proyek:

```bash
npm run dev
```

Vite mem-proxy `/sources`, `/docs`, `/redoc`, dan `/openapi.json` ke `127.0.0.1:8000`. Set `VITE_API_BASE_URL` hanya jika API berada di origin lain.

## Verifikasi

```bash
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:e2e

cd backend
.venv/bin/ruff check app tests
.venv/bin/mypy app
.venv/bin/pytest
```

Semua unit test memakai mock. Tidak ada live API request dalam test. Browser test memakai Chromium dan fixture jaringan lokal.

## Nano Recap

Fitur `Nano Recap` mengubah satu chapter menjadi video recap vertikal 1080x1920 dengan narasi suara opsional. Alurnya: pilih chapter, crop panel (buang iklan atau watermark), OCR per panel, ringkas dialog jadi draf naskah bahasa Indonesia lewat Gemini, sunting naskah, lalu render dengan narasi ElevenLabs.

Arsitektur:

- Status job tersimpan di Postgres (Neon via Marketplace) dan dipoll dari frontend.
- OCR dan render berjalan sebagai job asynchronous di Vercel Sandbox (snapshot berisi ffmpeg dan tesseract), bukan di serverless function.
- Berkas video final disimpan di Vercel Blob private dan diakses lewat endpoint streaming aplikasi.
- Kunci API ElevenLabs dimasukkan pengguna (BYOK), disimpan terenkripsi di server, dan tidak pernah ditampilkan lagi.
- Video dan UI menampilkan disclaimer hak cipta: recap bersifat fan-made dari materi berhak cipta pihak ketiga dan risiko unggah ditanggung pengguna.

Environment variable wajib fitur ini: `GEMINI_API_KEY`, `VAULTA_SECRET_KEY` (enkripsi kunci), `RECAP_WORKER_TOKEN` (auth callback worker), dan `RECAP_SANDBOX_SNAPSHOT`. `DATABASE_URL` serta `BLOB_READ_WRITE_TOKEN` diatur otomatis oleh Marketplace dan Blob store.

Menyiapkan ulang snapshot sandbox (jalankan dari repo root):

```bash
vercel sandbox run --name recap-tools --timeout 30m --vcpus 2 -- bash -lc "sudo apt-get update -qq && sudo apt-get install -y -qq --no-install-recommends ffmpeg tesseract-ocr tesseract-ocr-ind fonts-dejavu-core"
vercel sandbox snapshot recap-tools --stop --expiration 30d
printf '<snapshot-id>' | vercel env add RECAP_SANDBOX_SNAPSHOT --environment production
```

Migrasi skema recap dijalankan dari lingkungan Linux (CI atau sandbox):

```bash
python backend/scripts/migrate.py "$DATABASE_URL_UNPOOLED"
```

## Deployment Vercel

Produksi: <https://vaulta-sigma.vercel.app>

Aplikasi root `main.py` mengekspor FastAPI dan memanggil `app.frontend("/", directory="dist")`. Vercel mendeteksi preset FastAPI dari `pyproject.toml` (`entrypoint = "main:app"`), membangun Vite, lalu menyajikan frontend dan API melalui satu proyek. Install command proyek memasang dependensi Python lebih dulu (`pip install -r requirements.txt && npm ci`).

Konfigurasi wajib untuk fungsi penuh:

- `REDIS_URL`: Redis terkelola yang kompatibel dengan RESP dan TLS, misalnya Upstash.
- `NYORA_BASE_URL`: Nyora helper eksternal. Tanpa URL ini adapter Nyora tetap terdaftar tetapi down.
- `CONSUMET_BASE_URL`: Consumet eksternal. Tanpa URL ini adapter Consumet tetap terdaftar tetapi down.
- `KOMIKU_BASE_URL` dan `WESTMANGA_BASE_URL`: origin situs yang akan discrape.
- `CORS_ORIGINS`: origin tambahan yang diizinkan. Same-origin tidak memerlukan CORS.

Vercel tidak menjalankan Redis, Nyora helper, atau Consumet Docker sebagai proses persisten. Gunakan service terkelola atau host eksternal untuk ketiganya. Adapter yang belum dikonfigurasi akan ditandai down dan tidak menyebabkan crash aplikasi.

```bash
npx vercel login
npx vercel link
npx vercel env add REDIS_URL production
npx vercel --prod
```

Tambahkan secret melalui dashboard atau `vercel env add`, jangan masukkan secret ke file yang dicommit. Preview deployment dapat dibuat dengan `npx vercel` tanpa `--prod`.

## Rollback

Cari deployment sehat sebelumnya di dashboard Vercel, lalu gunakan **Redeploy** pada deployment tersebut. Setelah rollback, periksa:

```bash
curl -fsS https://DOMAIN_ANDA/sources
curl -fsS https://DOMAIN_ANDA/sources/health
curl -fsS https://DOMAIN_ANDA/
```

Jika perubahan hanya berupa konfigurasi adapter, pulihkan environment variable sebelumnya lalu redeploy.

## Dokumentasi backend

Lihat `backend/README.md` untuk konfigurasi adapter, cara menambah sumber, dan contoh `curl` untuk semua endpoint. OpenAPI tersedia di `/openapi.json`, Swagger UI di `/docs`, dan ReDoc di `/redoc`.

## Atribusi dan batasan

Tampilkan `Powered by MangaDex` pada UI yang menampilkan data MangaDex. Jangan pasang iklan berbayar pada halaman yang menampilkan data MangaDex. Scraper Komiku dan WestManga bersifat experimental dan dapat berubah ketika markup situs berubah.
