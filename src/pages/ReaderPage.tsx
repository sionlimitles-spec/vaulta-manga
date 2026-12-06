import { ArrowLeft } from '@phosphor-icons/react/dist/csr/ArrowLeft'
import { ArrowSquareOut } from '@phosphor-icons/react/dist/csr/ArrowSquareOut'
import { ImageBroken } from '@phosphor-icons/react/dist/csr/ImageBroken'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ErrorState } from '../components/States'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { useDelayedVisibility, useRequest } from '../hooks/useRequest'
import { getChapterPages, mangaPath } from '../lib/api'
import { decodeRouteParam } from '../lib/format'
import { sourceName } from '../lib/sources'
import type { PageImage } from '../types/api'

function ReaderImage({ page, mangaTitle }: { page: PageImage; mangaTitle: string }) {
  const [failed, setFailed] = useState(false)
  const [revision, setRevision] = useState(0)
  const width = page.width ?? 800
  const height = page.height ?? 1200
  const separator = page.url.includes('?') ? '&' : '?'
  const url = revision ? `${page.url}${separator}vaulta_retry=${revision}` : page.url

  if (failed) {
    return (
      <div className="reader-image-error" role="alert">
        <ImageBroken size={36} weight="duotone" aria-hidden="true" />
        <p>Halaman {page.index + 1} tidak dapat ditampilkan.</p>
        <div>
          <button className="button button-secondary" type="button" onClick={() => { setFailed(false); setRevision((value) => value + 1) }}>
            Muat ulang halaman
          </button>
          <a className="text-link" href={page.url} target="_blank" rel="noreferrer">
            Buka gambar langsung
            <ArrowSquareOut size={16} aria-hidden="true" />
          </a>
        </div>
      </div>
    )
  }

  return (
    <img
      className="reader-image"
      src={url}
      alt={`${mangaTitle}, halaman ${page.index + 1}`}
      width={width}
      height={height}
      loading={page.index === 0 ? 'eager' : 'lazy'}
      fetchPriority={page.index === 0 ? 'high' : 'auto'}
      onError={() => setFailed(true)}
    />
  )
}

export function ReaderPage() {
  const params = useParams()
  const [searchParams] = useSearchParams()
  const source = decodeRouteParam(params.source)
  const chapterId = decodeRouteParam(params.chapterId)
  const mangaId = searchParams.get('manga') ?? ''
  const mangaTitle = searchParams.get('title') || 'Manga'
  const label = searchParams.get('chapter') || 'Chapter'
  const lang = searchParams.get('lang')
  const { state, retry } = useRequest(
    JSON.stringify([source, chapterId, lang]),
    (signal) => getChapterPages(source, chapterId, lang, signal),
    Boolean(source && chapterId),
  )
  const loading = state.status === 'loading'
  const showLoading = useDelayedVisibility(loading)
  useDocumentTitle(`${label}, ${mangaTitle} di Vaulta`)

  return (
    <div className="reader-page">
      <header className="reader-header">
        <Link className="back-link" to={mangaId ? mangaPath(source, mangaId, lang === 'en' ? 'en' : 'id') : '/'}>
          <ArrowLeft size={19} aria-hidden="true" />
          Daftar chapter
        </Link>
        <div>
          <p>{mangaTitle}</p>
          <h1>{label}</h1>
          <span>{sourceName(source)}</span>
        </div>
      </header>

      {loading && showLoading ? (
        <div className="reader-loading" role="status">
          <p>Memuat halaman chapter</p>
          <div aria-hidden="true" />
        </div>
      ) : null}
      {state.status === 'error' ? <ErrorState error={state.error} onRetry={retry} /> : null}
      {state.status === 'success' && state.data.data.length === 0 ? (
        <section className="state-panel empty-state">
          <h2>Chapter ini belum memiliki gambar</h2>
          <p>Kembali ke daftar chapter dan pilih chapter lain.</p>
          <Link className="button button-secondary" to={mangaId ? mangaPath(source, mangaId, lang === 'en' ? 'en' : 'id') : '/'}>
            Lihat chapter lain
          </Link>
        </section>
      ) : null}

      {state.status === 'success' && state.data.data.length > 0 ? (
        <div className="reader-images" aria-label={`Halaman ${label}`}>
          {state.data.data.map((page) => (
            <ReaderImage key={`${page.index}:${page.url}`} page={page} mangaTitle={mangaTitle} />
          ))}
          <p className="reader-end">Akhir {label.toLowerCase()}</p>
          <Link className="button button-secondary" to={mangaId ? mangaPath(source, mangaId, lang === 'en' ? 'en' : 'id') : '/'}>
            Kembali ke daftar chapter
          </Link>
        </div>
      ) : null}
    </div>
  )
}
