import type { Language } from '../types/api'

export interface RecentSearch {
  query: string
  source: string
  lang: Language
}

const STORAGE_KEY = 'vaulta.recent-searches.v1'

export function readRecentSearches(): RecentSearch[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]')
    if (!Array.isArray(value)) return []
    return value.filter((item): item is RecentSearch => {
      if (!item || typeof item !== 'object') return false
      const candidate = item as Record<string, unknown>
      return (
        typeof candidate.query === 'string' &&
        typeof candidate.source === 'string' &&
        (candidate.lang === 'id' || candidate.lang === 'en')
      )
    })
  } catch {
    return []
  }
}

export function writeRecentSearches(searches: RecentSearch[]) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(searches.slice(0, 5)))
  } catch {
    // Recent searches remain available for this render when storage is blocked.
  }
}
