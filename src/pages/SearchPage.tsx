import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ErrorState, InlineNotice, LoadingGrid } from '../components/States'
import { MangaCard } from '../components/MangaCard'
import { Pagination } from '../components/Pagination'
import { RecentSearches } from '../components/RecentSearches'
import { SearchForm } from '../components/SearchForm'
import type { SearchSubmission } from '../components/SearchForm'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { useDelayedVisibility, useRequest } from '../hooks/useRequest'
import { searchManga } from '../lib/api'
import { readRecentSearches, writeRecentSearches } from '../lib/recentSearches'
import type { RecentSearch } from '../lib/recentSearches'
import { sourceName } from '../lib/sources'
import type { Language } from '../types/api'

function pageFromParams(value: string | null) {
  const page = Number(value)
  return Number.isInteger(page) && page > 0 ? page : 1
}

export function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [recent, setRecent] = useState<RecentSearch[]>(readRecentSearches)
  const query = searchParams.get('q')?.trim() ?? ''
  const source = searchParams.get('source') || 'mangadex'
  const lang: Language = searchParams.get('lang') === 'en' ? 'en' : 'id'
  const page = pageFromParams(searchParams.get('page'))
  const requestKey = JSON.stringify([query, source, lang, page])
  const { state, retry } = useRequest(
    requestKey,
    (signal) => searchManga({ source, query, lang, page, signal }),
    Boolean(query),
  )
  const loading = state.status === 'loading'
  const showLoading = useDelayedVisibility(loading)

  useDocumentTitle(query ? `${query}, pencarian manga di Vaulta` : 'Vaulta, cari manga dari berbagai sumber')

  function startSearch(submission: SearchSubmission) {
    const next = new URLSearchParams({
      q: submission.query,
      source: submission.source,
      lang: submission.lang,
      page: '1',
    })
    const nextRecent = [
      submission,
      ...recent.filter(
        (item) =>
          !(
            item.query === submission.query &&
            item.source === submission.source &&
            item.lang === submission.lang
          ),
      ),
    ].slice(0, 5)
    setRecent(nextRecent)
    writeRecentSearches(nextRecent)

    if (next.toString() === searchParams.toString()) retry()
    else setSearchParams(next)
  }

  function changePage(nextPage: number) {
    const next = new URLSearchParams(searchParams)
    next.set('page', String(nextPage))
    setSearchParams(next)
  }

  function removeRecent(item: RecentSearch) {
    const next = recent.filter((candidate) => candidate !== item)
    setRecent(next)
    writeRecentSearches(next)
  }

  function clearRecent() {
    setRecent([])
    writeRecentSearches([])
  }

  return (
    <div className="search-page">
      <section className="search-intro" aria-labelledby="search-title">
        <p className="section-kicker">Satu rak, beberapa sumber</p>
        <h1 id="search-title">{query ? `Hasil untuk “${query}”` : 'Judul apa yang ingin Anda baca?'}</h1>
        <p>
          Cari manga dari sumber pilihan Anda. Jika sumber utama tidak menghasilkan jawaban, Vaulta mencoba sumber berikutnya dan menunjukkan asal hasilnya.
        </p>
      </section>

      <SearchForm
        key={`${query}:${source}:${lang}`}
        initialQuery={query}
        initialSource={source}
        initialLang={lang}
        loading={loading}
        onSubmit={startSearch}
      />

      {!query ? (
        <RecentSearches
          items={recent}
          onSelect={startSearch}
          onRemove={removeRecent}
          onClear={clearRecent}
        />
      ) : null}

      <section className="search-results" aria-label="Hasil pencarian" aria-busy={loading}>
        {state.status === 'success' && state.data.meta.fallback_used ? (
          <InlineNotice>
            {sourceName(state.data.meta.requested_source ?? source)} tidak memberikan hasil. Hasil ini berasal dari{' '}
            <strong>{sourceName(state.data.meta.resolved_source ?? state.data.data.items[0]?.source ?? source)}</strong>.
          </InlineNotice>
        ) : null}

        {loading && showLoading ? <LoadingGrid /> : null}
        {loading && !showLoading ? <p className="visually-hidden" role="status">Menyiapkan pencarian</p> : null}

        {state.status === 'error' ? <ErrorState error={state.error} onRetry={retry} /> : null}

        {state.status === 'success' && state.data.data.items.length === 0 ? (
          <section className="state-panel empty-state" aria-labelledby="no-results-title">
            <h2 id="no-results-title">Belum ada judul yang cocok</h2>
            <p>Periksa ejaan, coba judul alternatif, atau pilih sumber lain. Kata kunci Anda tetap tersimpan di kolom pencarian.</p>
            <button className="button button-secondary" type="button" onClick={() => setSearchParams({})}>
              Hapus pencarian
            </button>
          </section>
        ) : null}

        {state.status === 'success' && state.data.data.items.length > 0 ? (
          <>
            <div className="results-context">
              <p>
                {state.data.data.total !== null
                  ? `${state.data.data.total} judul ditemukan`
                  : `Halaman ${state.data.data.page} dari ${sourceName(state.data.meta.resolved_source ?? source)}`}
              </p>
              <span>{lang === 'id' ? 'Chapter Indonesia' : 'English chapters'}</span>
            </div>
            <div className="manga-grid">
              {state.data.data.items.map((manga) => (
                <MangaCard key={`${manga.source}:${manga.id}`} manga={manga} lang={lang} />
              ))}
            </div>
            <Pagination
              page={page}
              hasNext={state.data.data.has_next}
              loading={loading}
              onPageChange={changePage}
            />
          </>
        ) : null}
      </section>
    </div>
  )
}
