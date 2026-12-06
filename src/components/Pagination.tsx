import { CaretLeft } from '@phosphor-icons/react/dist/csr/CaretLeft'
import { CaretRight } from '@phosphor-icons/react/dist/csr/CaretRight'

interface PaginationProps {
  page: number
  hasNext: boolean
  loading?: boolean
  onPageChange: (page: number) => void
  label?: string
}

export function Pagination({ page, hasNext, loading = false, onPageChange, label = 'Hasil' }: PaginationProps) {
  return (
    <nav className="pagination" aria-label={`Navigasi halaman ${label.toLowerCase()}`}>
      <button
        className="button button-secondary"
        type="button"
        disabled={page <= 1 || loading}
        onClick={() => onPageChange(page - 1)}
      >
        <CaretLeft size={18} aria-hidden="true" />
        Sebelumnya
      </button>
      <span aria-live="polite">Halaman {page}</span>
      <button
        className="button button-secondary"
        type="button"
        disabled={!hasNext || loading}
        onClick={() => onPageChange(page + 1)}
      >
        Berikutnya
        <CaretRight size={18} aria-hidden="true" />
      </button>
    </nav>
  )
}
