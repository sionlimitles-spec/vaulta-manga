import { BookOpen } from '@phosphor-icons/react/dist/csr/BookOpen'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { mangaPath } from '../lib/api'
import { sourceName } from '../lib/sources'
import type { Language, MangaSummary } from '../types/api'

const STATUS_LABELS: Record<MangaSummary['status'], string> = {
  ongoing: 'Berjalan',
  completed: 'Selesai',
  hiatus: 'Hiatus',
  cancelled: 'Dihentikan',
  unknown: 'Status tidak diketahui',
}

export function MangaCard({ manga, lang }: { manga: MangaSummary; lang: Language }) {
  const [imageFailed, setImageFailed] = useState(false)

  return (
    <article className="manga-card">
      <Link className="manga-card-link" to={mangaPath(manga.source, manga.id, lang)}>
        <div className="cover-frame">
          {manga.cover_url && !imageFailed ? (
            <img
              src={manga.cover_url}
              alt={`Sampul ${manga.title}`}
              width="512"
              height="768"
              loading="lazy"
              onError={() => setImageFailed(true)}
            />
          ) : (
            <div className="cover-fallback" role="img" aria-label={`Sampul ${manga.title} tidak tersedia`}>
              <BookOpen size={42} weight="duotone" aria-hidden="true" />
            </div>
          )}
        </div>
        <div className="manga-card-copy">
          <h2>{manga.title}</h2>
          <p>
            {sourceName(manga.source)} <span aria-hidden="true">/</span> {STATUS_LABELS[manga.status] ?? STATUS_LABELS.unknown}
          </p>
        </div>
      </Link>
    </article>
  )
}
