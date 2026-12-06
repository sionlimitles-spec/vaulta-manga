import { ArrowLeft } from '@phosphor-icons/react/dist/csr/ArrowLeft'
import { FilmSlate } from '@phosphor-icons/react/dist/csr/FilmSlate'
import { Microphone } from '@phosphor-icons/react/dist/csr/Microphone'
import { Plus } from '@phosphor-icons/react/dist/csr/Plus'
import { Trash } from '@phosphor-icons/react/dist/csr/Trash'
import { WarningCircle } from '@phosphor-icons/react/dist/csr/WarningCircle'
import { useCallback, useEffect, useRef, useState } from 'react'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import {
  createOcrJob,
  createRenderJob,
  deleteTtsKey,
  getChapterPages,
  getManga,
  getRecapJob,
  getRecapStatus,
  getRecapVoices,
  getSources,
  mangaPath,
  recapVideoPath,
  saveTtsKey,
  searchManga,
} from '../lib/api'
import type { Chapter, MangaSummary, PageImage, SourceInfo } from '../types/api'
import type { CropBox, RecapJob, RecapSegment, RecapStatus, RecapVoice } from '../types/recap'

interface PageCrop {
  pageIndex: number
  url: string
  headers: Record<string, string>
  crops: CropBox[]
}

interface ChapterMeta {
  source: string
  sourceName: string
  mangaId: string
  mangaTitle: string
  mangaUrl: string
  chapterId: string
  chapterLabel: string
  lang: 'id' | 'en'
}

type Step = 'chapter' | 'crop' | 'draft' | 'render'

const STEP_LABELS: Record<Step, string> = {
  chapter: 'Chapter',
  crop: 'Crop',
  draft: 'Naskah',
  render: 'Render',
}

function formatPercent(progress: number) {
  return `${Math.round(Math.min(Math.max(progress, 0), 1) * 100)}%`
}

function JobProgress({ job, label }: { job: RecapJob; label: string }) {
  return (
    <div className="recap-progress" role="status">
      <div className="recap-progress-head">
        <strong>{label}</strong>
        <span>{formatPercent(job.progress)}</span>
      </div>
      <div className="recap-progress-bar" aria-hidden="true">
        <div className="recap-progress-fill" style={{ width: formatPercent(job.progress) }} />
      </div>
      <p className="muted-small">
        {job.status === 'queued' ? 'Menunggu antrean' : 'Sedang diproses di worker sandbox'}
      </p>
    </div>
  )
}

function FailurePanel({ message, onBack }: { message: string; onBack: () => void }) {
  return (
    <div className="state-panel error-state" role="alert">
      <WarningCircle size={36} weight="duotone" aria-hidden="true" />
      <h2>Proses gagal</h2>
      <p>{message}</p>
      <button className="button button-secondary" type="button" onClick={onBack}>
        Kembali
      </button>
    </div>
  )
}

function ChapterStep({
  onSelected,
}: {
  onSelected: (pages: PageCrop[], meta: ChapterMeta) => void
}) {
  const [query, setQuery] = useState('')
  const [submitted, setSubmitted] = useState('')
  const [source, setSource] = useState('mangadex')
  const [lang, setLang] = useState<'id' | 'en'>('id')
  const [sources, setSources] = useState<SourceInfo[]>([])
  const [results, setResults] = useState<MangaSummary[]>([])
  const [searchError, setSearchError] = useState<string | null>(null)
  const [detail, setDetail] = useState<{ manga: MangaSummary; chapters: Chapter[] } | null>(null)
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [pageError, setPageError] = useState<string | null>(null)
  const [loadingPages, setLoadingPages] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    getSources(controller.signal)
      .then((envelope) => {
        setSources(envelope.data.filter((item) => item.enabled))
      })
      .catch(() => setSources([]))
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!submitted) return
    const controller = new AbortController()
    searchManga({ source, query: submitted, lang, page: 1, signal: controller.signal })
      .then((envelope) => {
        setResults(envelope.data.items)
        if (envelope.data.items.length === 0) {
          setSearchError('Tidak ada hasil. Coba kata kunci lain atau sumber lain.')
        }
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setSearchError(error instanceof Error ? error.message : 'Pencarian gagal.')
      })
    return () => controller.abort()
  }, [submitted, source, lang])

  const resetResults = () => {
    setDetail(null)
    setResults([])
    setSearchError(null)
  }

  const openManga = useCallback(
    async (manga: MangaSummary) => {
      setLoadingDetail(true)
      setSearchError(null)
      try {
        const envelope = await getManga({
          source: manga.source,
          mangaId: manga.id,
          lang,
          chapterPage: 1,
          chapterOrder: 'desc',
        })
        setDetail({ manga, chapters: envelope.data.chapters })
      } catch (error) {
        setSearchError(error instanceof Error ? error.message : 'Detail manga gagal dimuat.')
      } finally {
        setLoadingDetail(false)
      }
    },
    [lang],
  )

  const pickChapter = useCallback(
    async (chapter: Chapter) => {
      if (!detail) return
      setLoadingPages(true)
      setPageError(null)
      try {
        const envelope = await getChapterPages(chapter.source, chapter.id, lang)
        const pages: PageCrop[] = envelope.data.map((page: PageImage) => ({
          pageIndex: page.index,
          url: page.url,
          headers: page.headers ?? {},
          crops: [{ x: 0, y: 0, w: 1, h: 1 }],
        }))
        if (pages.length === 0) {
          setPageError('Chapter ini belum memiliki halaman gambar.')
          return
        }
        onSelected(pages, {
          source: chapter.source,
          sourceName:
            sources.find((item) => item.id === chapter.source)?.name ?? chapter.source,
          mangaId: detail.manga.id,
          mangaTitle: detail.manga.title,
          mangaUrl: new URL(
            mangaPath(chapter.source, detail.manga.id, lang),
            window.location.origin,
          ).toString(),
          chapterId: chapter.id,
          chapterLabel:
            chapter.number !== null ? `Chapter ${chapter.number}` : chapter.title ?? 'Chapter',
          lang,
        })
      } catch (error) {
        setPageError(error instanceof Error ? error.message : 'Halaman gagal dimuat.')
      } finally {
        setLoadingPages(false)
      }
    },
    [detail, lang, onSelected, sources],
  )

  return (
    <section className="recap-step" aria-labelledby="recap-chapter-title">
      <h2 id="recap-chapter-title">1. Pilih chapter sumber</h2>
      <p className="muted-small">
        Cari judulnya, pilih chapter, lalu atur area crop di langkah berikutnya.
      </p>
      <form
        className="recap-search"
        onSubmit={(event) => {
          event.preventDefault()
          resetResults()
          setSubmitted(query.trim())
        }}
      >
        <label className="field">
          <span>Kata kunci</span>
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="misal: yotsuba"
            required
          />
        </label>
        <label className="field">
          <span>Sumber</span>
          <select
            value={source}
            onChange={(event) => {
              resetResults()
              setSource(event.target.value)
            }}
          >
            {sources.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <div className="field" role="group" aria-label="Bahasa chapter">
          <span>Bahasa</span>
          <div className="lang-toggle">
            <button
              type="button"
              className={lang === 'id' ? 'chip chip-active' : 'chip'}
              onClick={() => {
                resetResults()
                setLang('id')
              }}
            >
              Indonesia
            </button>
            <button
              type="button"
              className={lang === 'en' ? 'chip chip-active' : 'chip'}
              onClick={() => {
                resetResults()
                setLang('en')
              }}
            >
              English
            </button>
          </div>
        </div>
        <button className="button button-primary" type="submit">
          Cari manga
        </button>
      </form>

      {searchError ? (
        <p className="form-error" role="alert">
          {searchError}
        </p>
      ) : null}

      {results.length > 0 && !detail ? (
        <ul className="recap-results">
          {results.map((item) => (
            <li key={item.id}>
              <button type="button" className="recap-result" onClick={() => openManga(item)}>
                <span className="recap-result-title">{item.title}</span>
                <span className="muted-small">
                  {item.source} / {item.status}
                </span>
              </button>
            </li>
          ))}
        </ul>
      ) : null}

      {loadingDetail ? <p className="muted-small">Memuat daftar chapter...</p> : null}

      {detail ? (
        <div className="recap-chapters">
          <h3>{detail.manga.title}</h3>
          <ul>
            {detail.chapters.map((chapter) => (
              <li key={chapter.id}>
                <button
                  type="button"
                  className="recap-chapter"
                  onClick={() => pickChapter(chapter)}
                  disabled={loadingPages}
                >
                  <span>
                    {chapter.number !== null ? `Chapter ${chapter.number}` : chapter.title}
                  </span>
                  <span className="muted-small">
                    {chapter.language}
                    {chapter.page_count ? ` - ${chapter.page_count} halaman` : ''}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <p className="muted-small">
            Menampilkan maksimal 50 chapter terbaru. Chapter lama dapat diakses lewat sumber lain.
          </p>
        </div>
      ) : null}

      {loadingPages ? <p className="muted-small">Memuat halaman gambar...</p> : null}
      {pageError ? (
        <p className="form-error" role="alert">
          {pageError}
        </p>
      ) : null}
    </section>
  )
}

function CropStep({
  pages,
  setPages,
  direction,
  setDirection,
  onBack,
  onGenerate,
  generating,
}: {
  pages: PageCrop[]
  setPages: (next: PageCrop[]) => void
  direction: 'rtl' | 'ltr'
  setDirection: (value: 'rtl' | 'ltr') => void
  onBack: () => void
  onGenerate: () => void
  generating: boolean
}) {
  const [selected, setSelected] = useState(0)
  const [draft, setDraft] = useState<CropBox | null>(null)
  const surfaceRef = useRef<HTMLDivElement | null>(null)
  const startRef = useRef<{ x: number; y: number } | null>(null)

  const pageIndex = Math.min(selected, pages.length - 1)
  const page = pages[pageIndex]
  if (!page) return null
  const totalCrops = pages.reduce((sum, item) => sum + item.crops.length, 0)

  const relative = (event: React.PointerEvent): { x: number; y: number } => {
    const rect = surfaceRef.current?.getBoundingClientRect()
    if (!rect) return { x: 0, y: 0 }
    return {
      x: Math.min(Math.max((event.clientX - rect.left) / rect.width, 0), 1),
      y: Math.min(Math.max((event.clientY - rect.top) / rect.height, 0), 1),
    }
  }

  const onPointerDown = (event: React.PointerEvent) => {
    if (event.button !== 0) return
    const point = relative(event)
    startRef.current = point
    setDraft({ x: point.x, y: point.y, w: 0, h: 0 })
    ;(event.currentTarget as HTMLElement).setPointerCapture(event.pointerId)
  }

  const onPointerMove = (event: React.PointerEvent) => {
    const start = startRef.current
    if (!start) return
    const point = relative(event)
    setDraft({
      x: Math.min(start.x, point.x),
      y: Math.min(start.y, point.y),
      w: Math.abs(point.x - start.x),
      h: Math.abs(point.y - start.y),
    })
  }

  const onPointerUp = () => {
    const start = startRef.current
    startRef.current = null
    if (draft && start && draft.w > 0.03 && draft.h > 0.03) {
      const next = [...pages]
      next[pageIndex] = { ...page, crops: [...page.crops, draft] }
      setPages(next)
    }
    setDraft(null)
  }

  const removeCrop = (index: number) => {
    const next = [...pages]
    next[pageIndex] = {
      ...page,
      crops: page.crops.filter((_, position) => position !== index),
    }
    setPages(next)
  }

  return (
    <section className="recap-step" aria-labelledby="recap-crop-title">
      <h2 id="recap-crop-title">2. Atur crop panel</h2>
      <p className="muted-small">
        Tarik kotak di atas halaman untuk membuang iklan atau watermark. Urutan baca{' '}
        {direction === 'rtl' ? 'kanan ke kiri (manga)' : 'kiri ke kanan (manhwa)'}, atas ke bawah.
      </p>
      <div className="recap-crop-toolbar">
        <div className="lang-toggle" role="group" aria-label="Arah baca">
          <button
            type="button"
            className={direction === 'rtl' ? 'chip chip-active' : 'chip'}
            onClick={() => setDirection('rtl')}
          >
            Manga (kanan ke kiri)
          </button>
          <button
            type="button"
            className={direction === 'ltr' ? 'chip chip-active' : 'chip'}
            onClick={() => setDirection('ltr')}
          >
            Manhwa (kiri ke kanan)
          </button>
        </div>
        <span className="muted-small">
          {pages.length} halaman / {totalCrops} kotak
        </span>
      </div>

      <div className="recap-filmstrip" role="tablist" aria-label="Pilih halaman">
        {pages.map((item, index) => (
          <button
            key={item.pageIndex}
            type="button"
            role="tab"
            aria-selected={index === pageIndex}
            className={index === pageIndex ? 'recap-thumb recap-thumb-active' : 'recap-thumb'}
            onClick={() => setSelected(index)}
          >
            <span>{item.pageIndex + 1}</span>
            <small>{item.crops.length} kotak</small>
          </button>
        ))}
      </div>

      <div
        className="recap-crop-surface"
        ref={surfaceRef}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        role="img"
        aria-label={`Halaman ${page.pageIndex + 1}, tarik untuk menambah kotak crop`}
      >
        <img src={page.url} alt={`Halaman ${page.pageIndex + 1}`} draggable={false} />
        {page.crops.map((box, index) => (
          <div
            key={`${box.x.toFixed(3)}-${box.y.toFixed(3)}-${index}`}
            className="recap-crop-box"
            style={{
              left: `${box.x * 100}%`,
              top: `${box.y * 100}%`,
              width: `${box.w * 100}%`,
              height: `${box.h * 100}%`,
            }}
          >
            <button
              type="button"
              className="recap-crop-delete"
              aria-label={`Hapus kotak ${index + 1}`}
              onClick={(event) => {
                event.stopPropagation()
                removeCrop(index)
              }}
              onPointerDown={(event) => event.stopPropagation()}
            >
              <Trash size={13} aria-hidden="true" />
            </button>
          </div>
        ))}
        {draft ? (
          <div
            className="recap-crop-box recap-crop-draft"
            style={{
              left: `${draft.x * 100}%`,
              top: `${draft.y * 100}%`,
              width: `${draft.w * 100}%`,
              height: `${draft.h * 100}%`,
            }}
          />
        ) : null}
      </div>

      <div className="recap-actions">
        <button className="button button-secondary" type="button" onClick={onBack}>
          <ArrowLeft size={16} aria-hidden="true" /> Ganti chapter
        </button>
        <button
          className="button button-primary"
          type="button"
          onClick={onGenerate}
          disabled={generating}
        >
          <FilmSlate size={16} aria-hidden="true" />
          {generating ? 'Menyiapkan job...' : 'Buat draf recap'}
        </button>
      </div>
    </section>
  )
}

function DraftStep({
  job,
  status,
  segments,
  setSegments,
  voices,
  voicesError,
  voiceId,
  setVoiceId,
  onBack,
  onRender,
  rendering,
  onKeyChanged,
}: {
  job: RecapJob | null
  status: RecapStatus | null
  segments: RecapSegment[]
  setSegments: (value: RecapSegment[]) => void
  voices: RecapVoice[]
  voicesError: string | null
  voiceId: string
  setVoiceId: (value: string) => void
  onBack: () => void
  onRender: () => void
  rendering: boolean
  onKeyChanged: () => void
}) {
  const [keyInput, setKeyInput] = useState('')
  const [savingKey, setSavingKey] = useState(false)
  const [keyError, setKeyError] = useState<string | null>(null)

  if (job && job.status !== 'done') {
    if (job.status === 'failed') {
      return <FailurePanel message={job.error ?? 'Proses OCR gagal.'} onBack={onBack} />
    }
    return (
      <section className="recap-step">
        <h2>3. Membuat draf naskah</h2>
        <JobProgress job={job} label="OCR dan peringkasan dialog" />
        <p className="muted-small">
          Worker membaca panel dengan OCR lalu meringkasnya dengan Gemini. Biasanya selesai dalam
          satu sampai dua menit.
        </p>
      </section>
    )
  }

  const saveKey = async () => {
    if (!keyInput.trim()) return
    setSavingKey(true)
    setKeyError(null)
    try {
      await saveTtsKey(keyInput.trim())
      setKeyInput('')
      onKeyChanged()
    } catch (error) {
      setKeyError(error instanceof Error ? error.message : 'Kunci gagal disimpan.')
    } finally {
      setSavingKey(false)
    }
  }

  const removeKey = async () => {
    try {
      await deleteTtsKey()
      onKeyChanged()
    } catch {
      // Status tetap seperti semula bila penghapusan gagal.
    }
  }

  const ttsReady = status?.tts_configured
  const selectedVoice = voices.find((voice) => voice.id === voiceId)

  return (
    <section className="recap-step" aria-labelledby="recap-draft-title">
      <h2 id="recap-draft-title">3. Sunting naskah recap</h2>
      <p className="muted-small">
        Naskah wajib Anda tinjau sebelum render. Setiap segmen menjadi satu potongan video dengan
        durasi mengikuti audio narasinya.
      </p>

      <div className="recap-tts">
        {ttsReady ? (
          <div className="recap-tts-ready">
            <Microphone size={18} aria-hidden="true" />
            <span>Kunci ElevenLabs tersimpan, terenkripsi di server dan tidak ditampilkan lagi.</span>
            <button className="button button-secondary" type="button" onClick={removeKey}>
              Hapus kunci
            </button>
          </div>
        ) : (
          <div className="recap-tts-form">
            <label className="field">
              <span>Kunci API ElevenLabs (BYOK)</span>
              <input
                type="password"
                value={keyInput}
                onChange={(event) => setKeyInput(event.target.value)}
                placeholder="sk_..."
                autoComplete="off"
              />
            </label>
            <button
              className="button button-secondary"
              type="button"
              onClick={saveKey}
              disabled={savingKey || !keyInput.trim()}
            >
              Simpan kunci
            </button>
            <p className="muted-small">
              Kunci disimpan terenkripsi di server dan tidak akan ditampilkan lagi.
            </p>
            {keyError ? (
              <p className="form-error" role="alert">
                {keyError}
              </p>
            ) : null}
          </div>
        )}
      </div>

      {ttsReady ? (
        <div className="recap-voice">
          <label className="field">
            <span>Suara narasi</span>
            <select value={voiceId} onChange={(event) => setVoiceId(event.target.value)}>
              <option value="">Pilih suara...</option>
              {voices.map((voice) => (
                <option key={voice.id} value={voice.id}>
                  {voice.name ?? voice.id}
                  {voice.gender ? ` (${voice.gender})` : ''}
                  {voice.language ? ` - ${voice.language}` : ''}
                </option>
              ))}
            </select>
          </label>
          {selectedVoice?.preview_url ? (
            <audio
              className="recap-voice-preview"
              controls
              preload="none"
              src={selectedVoice.preview_url}
            >
              Browser Anda tidak mendukung pemutar audio.
            </audio>
          ) : null}
          {voicesError ? (
            <p className="form-error" role="alert">
              {voicesError}
            </p>
          ) : null}
        </div>
      ) : null}

      <ol className="recap-segments">
        {segments.map((segment, index) => (
          <li key={segment.index}>
            <div className="recap-segment-head">
              <span>Segmen {index + 1}</span>
              <button
                type="button"
                className="icon-button"
                aria-label={`Hapus segmen ${index + 1}`}
                onClick={() =>
                  setSegments(
                    segments
                      .filter((item) => item.index !== segment.index)
                      .map((item, position) => ({ ...item, index: position })),
                  )
                }
              >
                <Trash size={16} aria-hidden="true" />
              </button>
            </div>
            <textarea
              value={segment.narration}
              rows={2}
              onChange={(event) =>
                setSegments(
                  segments.map((item) =>
                    item.index === segment.index
                      ? { ...item, narration: event.target.value }
                      : item,
                  ),
                )
              }
            />
          </li>
        ))}
      </ol>
      <button
        className="button button-secondary"
        type="button"
        onClick={() =>
          setSegments([
            ...segments,
            {
              index: segments.length,
              narration: '',
              panel: Math.max(0, segments.length - 1),
            },
          ])
        }
      >
        <Plus size={16} aria-hidden="true" /> Tambah segmen
      </button>

      <div className="recap-actions">
        <button className="button button-secondary" type="button" onClick={onBack}>
          <ArrowLeft size={16} aria-hidden="true" /> Kembali ke crop
        </button>
        <button
          className="button button-primary"
          type="button"
          onClick={onRender}
          disabled={rendering || !voiceId || segments.length === 0}
        >
          <FilmSlate size={16} aria-hidden="true" />
          {rendering ? 'Menyiapkan render...' : 'Render video'}
        </button>
      </div>
    </section>
  )
}

function RenderStep({
  job,
  meta,
  onBack,
}: {
  job: RecapJob | null
  meta: ChapterMeta | null
  onBack: () => void
}) {
  if (!job) {
    return (
      <section className="recap-step">
        <h2>4. Render</h2>
        <p className="muted-small">Menyiapkan job render...</p>
      </section>
    )
  }
  if (job.status === 'failed') {
    return <FailurePanel message={job.error ?? 'Proses render gagal.'} onBack={onBack} />
  }
  if (job.status !== 'done') {
    return (
      <section className="recap-step">
        <h2>4. Merender video</h2>
        <JobProgress job={job} label="TTS dan perakitan ffmpeg" />
        <p className="muted-small">
          Render berjalan di sandbox terpisah dan bisa memakan waktu beberapa menit. Biarkan tab
          ini terbuka untuk memantau statusnya.
        </p>
      </section>
    )
  }
  const video = job.result?.video
  return (
    <section className="recap-step" aria-labelledby="recap-done-title">
      <h2 id="recap-done-title">Video siap</h2>
      {video ? (
        <video className="recap-video" controls preload="metadata" src={recapVideoPath(job.id)}>
          Browser Anda tidak mendukung pemutaran video.
        </video>
      ) : (
        <p className="muted-small">Berkas video tidak ditemukan.</p>
      )}
      <div className="recap-actions">
        <a className="button button-primary" href={recapVideoPath(job.id)} download>
          Unduh MP4 {video ? `${video.width}x${video.height}` : '1080x1920'}
        </a>
        <button className="button button-secondary" type="button" onClick={onBack}>
          Buat recap lain
        </button>
      </div>
      <div className="recap-attribution">
        <p>
          <strong>{meta?.mangaTitle || job.manga_title}</strong> {job.chapter_label}
        </p>
        <p className="muted-small">
          Sumber: {job.source_id}. Video recap fan-made dibuat dari materi berhak cipta pihak
          ketiga. Risiko pelanggaran hak cipta atau takedown platform video ditanggung pengunggah,
          bukan aplikasi ini. Sertakan atribusi sumber saat mengunggah.
        </p>
      </div>
    </section>
  )
}

export function RecapPage() {
  useDocumentTitle('Nano Recap')
  const [step, setStep] = useState<Step>('chapter')
  const [status, setStatus] = useState<RecapStatus | null>(null)
  const [pages, setPages] = useState<PageCrop[]>([])
  const [meta, setMeta] = useState<ChapterMeta | null>(null)
  const [direction, setDirection] = useState<'rtl' | 'ltr'>('rtl')
  const [ocrJob, setOcrJob] = useState<RecapJob | null>(null)
  const [renderJob, setRenderJob] = useState<RecapJob | null>(null)
  const [segments, setSegments] = useState<RecapSegment[]>([])
  const [voices, setVoices] = useState<RecapVoice[]>([])
  const [voicesError, setVoicesError] = useState<string | null>(null)
  const [voiceId, setVoiceId] = useState('')
  const [generating, setGenerating] = useState(false)
  const [rendering, setRendering] = useState(false)
  const [stepError, setStepError] = useState<string | null>(null)

  const refreshStatus = useCallback(() => {
    getRecapStatus()
      .then(setStatus)
      .catch(() => setStatus(null))
  }, [])

  useEffect(() => {
    refreshStatus()
  }, [refreshStatus])

  useEffect(() => {
    if (step !== 'draft' || !status?.tts_configured || voices.length > 0) return
    const controller = new AbortController()
    getRecapVoices(controller.signal)
      .then((data) => {
        setVoices(data)
        setVoicesError(null)
        setVoiceId((current) => current || (data.length > 0 ? data[0].id : ''))
      })
      .catch((error: unknown) => {
        setVoicesError(error instanceof Error ? error.message : 'Daftar suara gagal dimuat.')
      })
    return () => controller.abort()
  }, [step, status?.tts_configured, voices.length])

  const pollJob = useCallback((kind: 'ocr' | 'render', jobId: string) => {
    const interval = window.setInterval(async () => {
      try {
        const job = await getRecapJob(jobId)
        if (kind === 'ocr') {
          setOcrJob(job)
          if (job.status === 'done') {
            const resultSegments = job.result?.segments ?? []
            if (resultSegments.length > 0) {
              setSegments(resultSegments)
              setStep('draft')
            } else {
              setStepError('Draf kosong: tidak ada panel yang terbaca.')
            }
            window.clearInterval(interval)
          } else if (job.status === 'failed') {
            window.clearInterval(interval)
          }
        } else {
          setRenderJob(job)
          if (job.status === 'done' || job.status === 'failed') {
            window.clearInterval(interval)
          }
        }
      } catch {
        // Polling berikutnya akan mencoba lagi.
      }
    }, 3000)
    return interval
  }, [])

  useEffect(() => {
    if (!ocrJob || ocrJob.status === 'done' || ocrJob.status === 'failed') return
    const interval = pollJob('ocr', ocrJob.id)
    return () => window.clearInterval(interval)
  }, [ocrJob, pollJob])

  useEffect(() => {
    if (!renderJob || renderJob.status === 'done' || renderJob.status === 'failed') return
    const interval = pollJob('render', renderJob.id)
    return () => window.clearInterval(interval)
  }, [renderJob, pollJob])

  const generateDraft = async () => {
    if (!meta) return
    setGenerating(true)
    setStepError(null)
    try {
      const job = await createOcrJob({
        source_id: meta.source,
        chapter_id: meta.chapterId,
        lang: meta.lang,
        manga_title: meta.mangaTitle,
        chapter_label: meta.chapterLabel,
        manga_url: meta.mangaUrl,
        direction,
        panels: pages.map((page) => ({
          page_index: page.pageIndex,
          image_url: page.url,
          image_headers: page.headers,
          crops: page.crops,
        })),
      })
      setOcrJob(job)
    } catch (error) {
      setStepError(error instanceof Error ? error.message : 'Job OCR gagal dibuat.')
    } finally {
      setGenerating(false)
    }
  }

  const startRender = async () => {
    if (!ocrJob) return
    setRendering(true)
    setStepError(null)
    try {
      const job = await createRenderJob({
        ocr_job_id: ocrJob.id,
        segments: segments
          .filter((segment) => segment.narration.trim().length > 0)
          .map((segment, index) => ({ ...segment, index })),
        voice_id: voiceId,
        manga_title: meta?.mangaTitle ?? '',
      })
      setRenderJob(job)
      setStep('render')
    } catch (error) {
      setStepError(error instanceof Error ? error.message : 'Job render gagal dibuat.')
    } finally {
      setRendering(false)
    }
  }

  const reset = () => {
    setStep('chapter')
    setPages([])
    setMeta(null)
    setOcrJob(null)
    setRenderJob(null)
    setSegments([])
    setVoiceId('')
    setStepError(null)
  }

  return (
    <div className="recap-page">
      <header className="recap-header">
        <p className="recap-eyebrow">Nano Recap</p>
        <h1>Dari chapter ke video recap</h1>
        <p className="muted-small">
          Pilih chapter, crop panel, tinjau naskah, lalu render video vertikal 1080x1920 dengan
          narasi. Video fan-made dari materi berhak cipta: risiko unggah ditanggung Anda.
        </p>
      </header>
      <ol className="recap-steps" aria-label="Langkah Nano Recap">
        {(['chapter', 'crop', 'draft', 'render'] as Step[]).map((item, index) => (
          <li
            key={item}
            className={item === step ? 'recap-step-item recap-step-active' : 'recap-step-item'}
            aria-current={item === step ? 'step' : undefined}
          >
            {index + 1}. {STEP_LABELS[item]}
          </li>
        ))}
      </ol>
      {stepError ? (
        <p className="form-error" role="alert">
          {stepError}
        </p>
      ) : null}
      {step === 'chapter' ? (
        <ChapterStep
          onSelected={(nextPages, nextMeta) => {
            setPages(nextPages)
            setMeta(nextMeta)
            setDirection('rtl')
            setStep('crop')
          }}
        />
      ) : null}
      {step === 'crop' ? (
        <CropStep
          pages={pages}
          setPages={setPages}
          direction={direction}
          setDirection={setDirection}
          onBack={reset}
          onGenerate={generateDraft}
          generating={generating}
        />
      ) : null}
      {step === 'draft' ? (
        <DraftStep
          job={ocrJob}
          status={status}
          segments={segments}
          setSegments={setSegments}
          voices={voices}
          voicesError={voicesError}
          voiceId={voiceId}
          setVoiceId={setVoiceId}
          onBack={() => setStep('crop')}
          onRender={startRender}
          rendering={rendering}
          onKeyChanged={refreshStatus}
        />
      ) : null}
      {step === 'render' ? <RenderStep job={renderJob} meta={meta} onBack={reset} /> : null}
    </div>
  )
}
