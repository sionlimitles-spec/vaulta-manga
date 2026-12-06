import { MagnifyingGlass } from '@phosphor-icons/react/dist/csr/MagnifyingGlass'
import { useRef, useState } from 'react'
import { SOURCE_OPTIONS, supportsLanguage } from '../lib/sources'
import type { Language } from '../types/api'

export interface SearchSubmission {
  query: string
  source: string
  lang: Language
}

interface SearchFormProps {
  initialQuery: string
  initialSource: string
  initialLang: Language
  loading: boolean
  onSubmit: (submission: SearchSubmission) => void
}

export function SearchForm({ initialQuery, initialSource, initialLang, loading, onSubmit }: SearchFormProps) {
  const [query, setQuery] = useState(initialQuery)
  const [source, setSource] = useState(initialSource)
  const [lang, setLang] = useState<Language>(initialLang)
  const [error, setError] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)

  function changeLanguage(nextLang: Language) {
    setLang(nextLang)
    if (!supportsLanguage(source, nextLang)) setSource('mangadex')
  }

  function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = query.trim()
    if (!trimmed) {
      setError('Tulis judul manga yang ingin dicari.')
      inputRef.current?.focus()
      return
    }
    setError('')
    onSubmit({ query: trimmed, source, lang })
  }

  return (
    <form className="search-form" role="search" onSubmit={submit} noValidate>
      <div className="search-primary-row">
        <div className="field search-input-field">
          <label htmlFor="manga-query">Judul manga</label>
          <div className="search-input-wrap">
            <MagnifyingGlass size={22} aria-hidden="true" />
            <input
              ref={inputRef}
              id="manga-query"
              name="q"
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Contoh: Frieren"
              autoComplete="off"
              maxLength={120}
              aria-invalid={Boolean(error)}
              aria-describedby={error ? 'query-error' : 'query-hint'}
            />
          </div>
          {error ? (
            <p className="field-error" id="query-error" role="alert">
              {error}
            </p>
          ) : (
            <p className="field-hint" id="query-hint">
              Pencarian kosong di sumber utama akan dicoba ke sumber berikutnya.
            </p>
          )}
        </div>
        <button className="button button-primary search-submit" type="submit" disabled={loading} aria-busy={loading}>
          <MagnifyingGlass size={20} aria-hidden="true" />
          {loading ? 'Mencari judul' : 'Cari manga'}
        </button>
      </div>

      <div className="search-filters">
        <div className="field source-field">
          <label htmlFor="manga-source">Sumber</label>
          <select id="manga-source" value={source} onChange={(event) => setSource(event.target.value)}>
            {SOURCE_OPTIONS.map((option) => (
              <option
                key={option.id}
                value={option.id}
                disabled={!option.languages.includes(lang)}
              >
                {option.name}
                {!option.languages.includes(lang) ? ' (tidak tersedia untuk bahasa ini)' : ''}
              </option>
            ))}
          </select>
        </div>

        <fieldset className="language-fieldset">
          <legend>Bahasa chapter</legend>
          <div className="segmented-control">
            {(['id', 'en'] as const).map((option) => (
              <label key={option}>
                <input
                  type="radio"
                  name="language"
                  value={option}
                  checked={lang === option}
                  onChange={() => changeLanguage(option)}
                />
                <span>{option === 'id' ? 'Indonesia' : 'English'}</span>
              </label>
            ))}
          </div>
        </fieldset>
      </div>
    </form>
  )
}
