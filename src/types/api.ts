export type Language = 'id' | 'en'
export type SourceStatus = 'healthy' | 'degraded' | 'down'
export type MangaStatus = 'ongoing' | 'completed' | 'hiatus' | 'cancelled' | 'unknown'

export interface ApiMeta {
  request_id?: string
  requested_source?: string
  resolved_source?: string
  fallback_used?: boolean
  cache_hit?: boolean
  attempts?: Array<{
    source: string
    status: string
    latency_ms?: number
  }>
}

export interface ApiEnvelope<T> {
  data: T
  meta: ApiMeta
}

export interface MangaSummary {
  id: string
  source: string
  title: string
  alt_titles: string[]
  cover_url: string | null
  status: MangaStatus
  tags: string[]
  description: string | null
  original_language: string | null
}

export interface Chapter {
  id: string
  source: string
  manga_id: string
  number: number | null
  title: string | null
  language: string
  published_at: string | null
  page_count: number | null
}

export interface PageImage {
  index: number
  url: string
  width: number | null
  height: number | null
  headers: Record<string, string>
}

export interface Pagination {
  page: number
  limit: number
  total: number | null
  has_next: boolean
}

export interface SearchResult {
  items: MangaSummary[]
  page: number
  limit: number
  total: number | null
  has_next: boolean
}

export interface MangaDetail extends MangaSummary {
  authors: string[]
  chapters: Chapter[]
  chapter_pagination: Pagination
}

export interface SourceAttribution {
  text: string
  url: string
}

export interface SourceHealth {
  status: SourceStatus
  latency_ms: number | null
  checked_at: string | null
  reason: string | null
}

export interface SourceInfo {
  id: string
  name: string
  languages: string[]
  experimental: boolean
  enabled: boolean
  attribution: SourceAttribution | null
  status?: SourceStatus
  health?: SourceHealth | null
  latency_ms?: number | null
  checked_at?: string | null
  reason?: string | null
}

export interface SourcesHealthReport {
  status: SourceStatus
  sources: SourceInfo[]
  checked_at?: string
}
