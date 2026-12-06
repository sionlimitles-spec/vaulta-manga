import type { ApiEnvelope, MangaDetail, MangaSummary, SearchResult, SourceInfo } from '../types/api'

export function envelope<T>(data: T): ApiEnvelope<T> {
  return {
    data,
    meta: {
      request_id: 'req-test-1',
      requested_source: 'mangadex',
      resolved_source: 'mangadex',
      fallback_used: false,
      cache_hit: false,
    },
  }
}

export const manga: MangaSummary = {
  id: 'manga-1',
  source: 'mangadex',
  title: 'Frieren: Beyond Journey’s End',
  alt_titles: ['Sousou no Frieren'],
  cover_url: 'https://images.test/frieren.jpg',
  status: 'ongoing',
  tags: ['Adventure', 'Fantasy'],
  description: 'Perjalanan seorang elf setelah pahlawan mereka menang.',
  original_language: 'ja',
}

export const detail: MangaDetail = {
  ...manga,
  authors: ['Kanehito Yamada', 'Tsukasa Abe'],
  chapters: [
    {
      id: 'chapter-1',
      source: 'mangadex',
      manga_id: manga.id,
      number: 1,
      title: 'Perjalanan berakhir',
      language: 'id',
      published_at: '2026-01-01T00:00:00+00:00',
      page_count: 12,
    },
    {
      id: 'chapter-2',
      source: 'mangadex',
      manga_id: manga.id,
      number: 2,
      title: null,
      language: 'id',
      published_at: null,
      page_count: null,
    },
  ],
  chapter_pagination: { page: 1, limit: 50, total: 2, has_next: false },
}

export const searchResult: SearchResult = {
  items: [manga],
  page: 1,
  limit: 20,
  total: 1,
  has_next: false,
}

export const sources: SourceInfo[] = [
  {
    id: 'mangadex',
    name: 'MangaDex',
    languages: ['id', 'en'],
    experimental: false,
    enabled: true,
    attribution: { text: 'Powered by MangaDex', url: 'https://mangadex.org' },
    status: 'degraded',
    checked_at: null,
    reason: null,
  },
]

export function jsonResponse(payload: unknown, status = 200) {
  return new Response(JSON.stringify(payload), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}
