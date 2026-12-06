import type { Language } from '../types/api'

export interface SourceOption {
  id: string
  name: string
  languages: Language[]
}

export const SOURCE_OPTIONS: SourceOption[] = [
  { id: 'mangadex', name: 'MangaDex', languages: ['id', 'en'] },
  { id: 'nyora', name: 'Nyora', languages: ['id'] },
  { id: 'consumet', name: 'Consumet', languages: ['en'] },
  { id: 'komiku', name: 'Komiku', languages: ['id'] },
  { id: 'westmanga', name: 'WestManga', languages: ['id'] },
]

export function sourceName(sourceId: string) {
  return SOURCE_OPTIONS.find((source) => source.id === sourceId)?.name ?? sourceId
}

export function supportsLanguage(sourceId: string, lang: Language) {
  return SOURCE_OPTIONS.find((source) => source.id === sourceId)?.languages.includes(lang) ?? true
}
