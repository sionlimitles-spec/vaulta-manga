import type {
  ApiEnvelope,
  Language,
  MangaDetail,
  PageImage,
  SearchResult,
  SourceInfo,
  SourcesHealthReport,
} from '../types/api'
import type {
  CropPanel,
  RecapJob,
  RecapSegment,
  RecapStatus,
  RecapVoice,
} from '../types/recap'

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? ''

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly requestId?: string,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

interface ProblemDetails {
  title?: string
  detail?: string
  request_id?: string
  instance?: string
}

async function request<T>(
  path: string,
  signal?: AbortSignal,
  init?: RequestInit,
): Promise<ApiEnvelope<T>> {
  let response: Response

  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...init,
      headers: { Accept: 'application/json', ...(init?.headers ?? {}) },
      signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('Tidak dapat terhubung ke layanan Vaulta. Periksa koneksi lalu coba lagi.', 0)
  }

  const contentType = response.headers.get('content-type') ?? ''
  const payload: unknown = contentType.includes('json') ? await response.json() : null

  if (!response.ok) {
    const problem = (payload ?? {}) as ProblemDetails
    throw new ApiError(
      problem.detail ?? problem.title ?? `Layanan mengembalikan status ${response.status}.`,
      response.status,
      problem.request_id ?? problem.instance,
    )
  }

  return payload as ApiEnvelope<T>
}

export function getSources(signal?: AbortSignal) {
  return request<SourceInfo[]>('/sources', signal)
}

export function checkSourceHealth(signal?: AbortSignal) {
  return request<SourcesHealthReport>('/sources/health', signal)
}

interface SearchParams {
  source: string
  query: string
  lang: Language
  page: number
  signal?: AbortSignal
}

export function searchManga({ source, query, lang, page, signal }: SearchParams) {
  const params = new URLSearchParams({
    q: query,
    lang,
    page: String(page),
    limit: '20',
  })
  return request<SearchResult>(`/sources/${encodeURIComponent(source)}/search?${params}`, signal)
}

interface MangaParams {
  source: string
  mangaId: string
  lang: Language
  chapterPage: number
  chapterOrder: 'asc' | 'desc'
  signal?: AbortSignal
}

export function getManga({ source, mangaId, lang, chapterPage, chapterOrder, signal }: MangaParams) {
  const params = new URLSearchParams({
    lang,
    chapter_page: String(chapterPage),
    chapter_limit: '50',
    chapter_order: chapterOrder,
  })
  return request<MangaDetail>(
    `/sources/${encodeURIComponent(source)}/manga/${encodeURIComponent(mangaId)}?${params}`,
    signal,
  )
}

export function getChapterPages(
  source: string,
  chapterId: string,
  lang: string | null,
  signal?: AbortSignal,
) {
  const params = new URLSearchParams()
  if (lang === 'id' || lang === 'en') params.set('lang', lang)
  return request<PageImage[]>(
    `/sources/${encodeURIComponent(source)}/chapters/${encodeURIComponent(chapterId)}/pages?${params}`,
    signal,
  )
}

export function chapterImageUrl(
  source: string,
  chapterId: string,
  index: number,
  lang: string | null,
) {
  const params = new URLSearchParams()
  if (lang === 'id' || lang === 'en') params.set('lang', lang)
  const query = params.toString()
  return `${API_BASE}/sources/${encodeURIComponent(source)}/chapters/${encodeURIComponent(chapterId)}/pages/${index}/image${query ? `?${query}` : ''}`
}

export function mangaPath(source: string, mangaId: string, lang: Language) {
  return `/manga/${encodeURIComponent(source)}/${encodeURIComponent(mangaId)}?lang=${lang}`
}

// Nano Recap

export function getRecapStatus(signal?: AbortSignal) {
  return request<RecapStatus>('/recap/status', signal).then((envelope) => envelope.data)
}

export async function saveTtsKey(apiKey: string): Promise<void> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}/recap/tts-key`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ api_key: apiKey }),
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('Tidak dapat terhubung ke layanan Vaulta. Periksa koneksi lalu coba lagi.', 0)
  }
  if (!response.ok) {
    const problem = (await response.json().catch(() => ({}))) as ProblemDetails
    throw new ApiError(problem.detail ?? 'Kunci tidak dapat disimpan.', response.status)
  }
}

export async function deleteTtsKey(): Promise<void> {
  let response: Response
  try {
    response = await fetch(`${API_BASE}/recap/tts-key`, { method: 'DELETE' })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError('Tidak dapat terhubung ke layanan Vaulta. Periksa koneksi lalu coba lagi.', 0)
  }
  if (!response.ok) {
    throw new ApiError('Kunci tidak dapat dihapus.', response.status)
  }
}

export function getRecapVoices(signal?: AbortSignal) {
  return request<RecapVoice[]>('/recap/voices', signal).then((envelope) => envelope.data)
}

export interface OcrJobParams {
  source_id: string
  chapter_id: string
  lang: Language
  manga_title: string
  chapter_label: string
  manga_url: string
  direction: 'rtl' | 'ltr'
  panels: CropPanel[]
}

export async function createOcrJob(params: OcrJobParams): Promise<RecapJob> {
  const envelope = await request<RecapJob>('/recap/ocr-jobs', undefined, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  })
  return envelope.data
}

export interface RenderJobParams {
  ocr_job_id: string
  segments: RecapSegment[]
  voice_id: string
  manga_title: string
}

export async function createRenderJob(params: RenderJobParams): Promise<RecapJob> {
  const envelope = await request<RecapJob>('/recap/render-jobs', undefined, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  })
  return envelope.data
}

export function getRecapJob(jobId: string, signal?: AbortSignal) {
  return request<RecapJob>(`/recap/jobs/${encodeURIComponent(jobId)}`, signal).then(
    (envelope) => envelope.data,
  )
}

export function recapVideoPath(jobId: string) {
  return `${API_BASE}/recap/jobs/${encodeURIComponent(jobId)}/video`
}

interface ReaderPathParams {
  source: string
  chapterId: string
  mangaId: string
  mangaTitle: string
  chapterLabel: string
  lang: Language
}

export function readerPath({
  source,
  chapterId,
  mangaId,
  mangaTitle,
  chapterLabel,
  lang,
}: ReaderPathParams) {
  const params = new URLSearchParams({ manga: mangaId, title: mangaTitle, chapter: chapterLabel, lang })
  return `/read/${encodeURIComponent(source)}/${encodeURIComponent(chapterId)}?${params}`
}
