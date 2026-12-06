import type {
  ApiEnvelope,
  Language,
  MangaDetail,
  PageImage,
  SearchResult,
  SourceInfo,
  SourcesHealthReport,
} from '../types/api'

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

async function request<T>(path: string, signal?: AbortSignal): Promise<ApiEnvelope<T>> {
  let response: Response

  try {
    response = await fetch(`${API_BASE}${path}`, {
      headers: { Accept: 'application/json' },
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
