import { ArrowLeft } from '@phosphor-icons/react/dist/csr/ArrowLeft'
import { BookOpen } from '@phosphor-icons/react/dist/csr/BookOpen'
import { CalendarBlank } from '@phosphor-icons/react/dist/csr/CalendarBlank'
import { FileText } from '@phosphor-icons/react/dist/csr/FileText'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ErrorState, LoadingGrid } from '../components/States'
import { Pagination } from '../components/Pagination'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { useDelayedVisibility, useRequest } from '../hooks/useRequest'
import { getManga, readerPath } from '../lib/api'
import { chapterLabel, decodeRouteParam, formatChapterDate, formatLanguage } from '../lib/format'
import { sourceName } from '../lib/sources'
import type { Language } from '../types/api'

export function MangaDetailPage() {
  const params = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const [coverFailed, setCoverFailed] = useState(false)
  const source = decodeRouteParam(params.source)
  const mangaId = decodeRouteParam(params.mangaId)
  const lang: Language = searchParams.get('lang') === 'en' ? 'en' : 'id'
  const chapterPage = Math.max(1, Number(searchParams.get('chapter_page')) || 1)
  const chapterOrder = searchParams.get('order') === 'desc' ? 'desc' : 'asc'
  const { state, retry } = useRequest(
    JSON.stringify([source, mangaId, lang, chapterPage, chapterOrder]),
    (signal) => getManga({ source, mangaId, lang, chapterPage, chapterOrder, signal }),
    Boolean(source && mangaId),
  )
  const loading = state.status === 'loading'
  const showLoading = useDelayedVisibility(loading)
  const title = state.status === 'success' ? state.data.data.title : 'Detail manga'
  useDocumentTitle(`${title} di Vaulta`)

  function changeChapterPage(page: number) {
    const next = new URLSearchParams(searchParams)
    next.set('chapter_page', String(page))
    setSearchParams(next)
  }

  function changeOrder(order: 'asc' | 'desc') {
    const next = new URLSearchParams(searchParams)
    next.set('order', order)
    next.set('chapter_page', '1')
    setSearchParams(next)
  }

  if (!source || !mangaId) {
    return (
      <section className="state-panel error-state">
        <h1>Alamat manga tidak lengkap</h1>
        <Link className="button button-primary" to="/">Kembali ke pencarian</Link>
      </section>
    )
  }

  return (
    <div className="detail-page">
      <Link className="back-link" to="/">
        <ArrowLeft size={19} aria-hidden="true" />
        Kembali ke pencarian
      </Link>

      {loading && showLoading ? <LoadingGrid label="Memuat detail dan daftar chapter" /> : null}
      {state.status === 'error' ? <ErrorState error={state.error} onRetry={retry} /> : null}

      {state.status === 'success' ? (
        <>
          <section className="manga-detail-hero" aria-labelledby="manga-title">
            <div className="detail-cover cover-frame">
              {state.data.data.cover_url && !coverFailed ? (
                <img
                  src={state.data.data.cover_url}
                  alt={`Sampul ${state.data.data.title}`}
                  width="512"
                  height="768"
                  fetchPriority="high"
                  onError={() => setCoverFailed(true)}
                />
              ) : (
                <div className="cover-fallback" role="img" aria-label="Sampul tidak tersedia">
                  <BookOpen size={52} weight="duotone" aria-hidden="true" />
                </div>
              )}
            </div>
            <div className="detail-copy">
              <p className="section-kicker">{sourceName(state.data.data.source)}</p>
              <h1 id="manga-title">{state.data.data.title}</h1>
              {state.data.data.alt_titles.length > 0 ? (
                <p className="alt-titles">{state.data.data.alt_titles.join(' / ')}</p>
              ) : null}
              <dl className="manga-metadata">
                <div>
                  <dt>Status</dt>
                  <dd>{state.data.data.status}</dd>
                </div>
                <div>
                  <dt>Bahasa asli</dt>
                  <dd>{state.data.data.original_language?.toUpperCase() ?? 'Tidak diketahui'}</dd>
                </div>
                {state.data.data.authors.length > 0 ? (
                  <div>
                    <dt>Penulis</dt>
                    <dd>{state.data.data.authors.join(', ')}</dd>
                  </div>
                ) : null}
              </dl>
              {state.data.data.description ? <p className="synopsis">{state.data.data.description}</p> : null}
              {state.data.data.tags.length > 0 ? (
                <p className="tag-list"><span>Tag:</span> {state.data.data.tags.join(', ')}</p>
              ) : null}
            </div>
          </section>

          <section className="chapter-section" aria-labelledby="chapter-title">
            <div className="chapter-section-header">
              <div>
                <p className="section-kicker">Pilih punggung buku</p>
                <h2 id="chapter-title">Daftar chapter</h2>
              </div>
              <label className="chapter-order">
                Urutan
                <select value={chapterOrder} onChange={(event) => changeOrder(event.target.value as 'asc' | 'desc')}>
                  <option value="asc">Terlama lebih dulu</option>
                  <option value="desc">Terbaru lebih dulu</option>
                </select>
              </label>
            </div>

            {state.data.data.chapters.length === 0 ? (
              <div className="state-panel empty-state">
                <FileText size={38} weight="duotone" aria-hidden="true" />
                <h3>Chapter untuk bahasa ini belum tersedia</h3>
                <p>Coba bahasa lain atau periksa kembali nanti.</p>
              </div>
            ) : (
              <ol className="chapter-list">
                {state.data.data.chapters.map((chapter) => {
                  const published = formatChapterDate(chapter.published_at)
                  const label = chapterLabel(chapter.number, chapter.title)
                  return (
                    <li key={`${chapter.source}:${chapter.id}`}>
                      <Link
                        to={readerPath({
                          source: chapter.source,
                          chapterId: chapter.id,
                          mangaId: state.data.data.id,
                          mangaTitle: state.data.data.title,
                          chapterLabel: label,
                          lang: chapter.language === 'en' ? 'en' : 'id',
                        })}
                      >
                        <span className="chapter-bookmark" aria-hidden="true" />
                        <span className="chapter-number">{chapter.number ?? '•'}</span>
                        <span className="chapter-name">
                          <strong>{label}</strong>
                          <small>
                            {formatLanguage(chapter.language)}
                            {chapter.page_count !== null ? `, ${chapter.page_count} halaman` : ''}
                          </small>
                        </span>
                        {published ? (
                          <time dateTime={chapter.published_at ?? undefined}>
                            <CalendarBlank size={16} aria-hidden="true" />
                            {published}
                          </time>
                        ) : null}
                      </Link>
                    </li>
                  )
                })}
              </ol>
            )}
            <Pagination
              page={chapterPage}
              hasNext={state.data.data.chapter_pagination.has_next}
              loading={loading}
              onPageChange={changeChapterPage}
              label="Chapter"
            />
          </section>
        </>
      ) : null}
    </div>
  )
}
