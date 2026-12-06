export function decodeRouteParam(value: string | undefined) {
  if (!value) return ''
  try {
    return decodeURIComponent(value)
  } catch {
    return value
  }
}

export function chapterLabel(number: number | null, title: string | null) {
  const prefix = number === null ? 'Chapter khusus' : `Chapter ${number}`
  return title ? `${prefix}: ${title}` : prefix
}

export function formatChapterDate(value: string | null) {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return new Intl.DateTimeFormat('id-ID', { dateStyle: 'medium' }).format(date)
}

export function formatLanguage(language: string) {
  if (language === 'id') return 'Indonesia'
  if (language === 'en') return 'English'
  return language.toUpperCase()
}
