import { ClockCounterClockwise } from '@phosphor-icons/react/dist/csr/ClockCounterClockwise'
import { X } from '@phosphor-icons/react/dist/csr/X'
import type { RecentSearch } from '../lib/recentSearches'
import { sourceName } from '../lib/sources'

interface RecentSearchesProps {
  items: RecentSearch[]
  onSelect: (item: RecentSearch) => void
  onRemove: (item: RecentSearch) => void
  onClear: () => void
}

export function RecentSearches({ items, onSelect, onRemove, onClear }: RecentSearchesProps) {
  if (items.length === 0) return null

  return (
    <section className="recent-searches" aria-labelledby="recent-title">
      <div className="section-heading-row">
        <h2 id="recent-title">
          <ClockCounterClockwise size={20} aria-hidden="true" />
          Pencarian terakhir
        </h2>
        <button className="text-button" type="button" onClick={onClear}>
          Hapus semua
        </button>
      </div>
      <ul>
        {items.map((item) => (
          <li key={`${item.source}:${item.lang}:${item.query}`}>
            <button className="recent-query" type="button" onClick={() => onSelect(item)}>
              <span>{item.query}</span>
              <small>
                {sourceName(item.source)}, {item.lang === 'id' ? 'Indonesia' : 'English'}
              </small>
            </button>
            <button
              className="icon-button remove-recent"
              type="button"
              aria-label={`Hapus pencarian ${item.query}`}
              onClick={() => onRemove(item)}
            >
              <X size={17} aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
