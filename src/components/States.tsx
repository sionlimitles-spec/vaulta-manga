import { Books } from '@phosphor-icons/react/dist/csr/Books'
import { MagnifyingGlass } from '@phosphor-icons/react/dist/csr/MagnifyingGlass'
import { WarningCircle } from '@phosphor-icons/react/dist/csr/WarningCircle'
import type { ApiError } from '../lib/api'

export function LoadingGrid({ label = 'Memuat hasil pencarian' }: { label?: string }) {
  return (
    <div className="loading-region" role="status" aria-live="polite">
      <p className="loading-label">{label}</p>
      <div className="manga-grid" aria-hidden="true">
        {Array.from({ length: 8 }, (_, index) => (
          <div className="manga-card skeleton-card" key={index}>
            <div className="skeleton-cover" />
            <div className="skeleton-line skeleton-line-wide" />
            <div className="skeleton-line" />
          </div>
        ))}
      </div>
    </div>
  )
}

interface EmptyStateProps {
  title: string
  description: string
  actionLabel?: string
  onAction?: () => void
  icon?: 'books' | 'search'
}

export function EmptyState({
  title,
  description,
  actionLabel,
  onAction,
  icon = 'books',
}: EmptyStateProps) {
  const Icon = icon === 'search' ? MagnifyingGlass : Books
  return (
    <section className="state-panel empty-state" aria-labelledby="empty-title">
      <Icon size={40} weight="duotone" aria-hidden="true" />
      <h2 id="empty-title">{title}</h2>
      <p>{description}</p>
      {actionLabel && onAction ? (
        <button className="button button-secondary" type="button" onClick={onAction}>
          {actionLabel}
        </button>
      ) : null}
    </section>
  )
}

export function ErrorState({ error, onRetry }: { error: ApiError; onRetry: () => void }) {
  return (
    <section className="state-panel error-state" role="alert" aria-labelledby="error-title">
      <WarningCircle size={36} weight="duotone" aria-hidden="true" />
      <h2 id="error-title">Data belum dapat dimuat</h2>
      <p>{error.message}</p>
      {error.requestId ? <p className="support-id">ID permintaan: {error.requestId}</p> : null}
      <button className="button button-secondary" type="button" onClick={onRetry}>
        Coba muat lagi
      </button>
    </section>
  )
}

export function InlineNotice({ children, tone = 'info' }: { children: React.ReactNode; tone?: 'info' | 'warning' }) {
  return (
    <p className={`inline-notice inline-notice-${tone}`} role={tone === 'warning' ? 'alert' : 'status'}>
      {children}
    </p>
  )
}
