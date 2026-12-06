import { screen } from '@testing-library/react'
import { ReaderPage } from './ReaderPage'
import { envelope, jsonResponse } from '../test/fixtures'
import { renderAt } from '../test/utils'

const pages = [
  { index: 0, url: 'https://images.test/page-1.jpg', width: 800, height: 1200, headers: {} },
  { index: 1, url: 'https://images.test/page-2.jpg', width: 800, height: 1200, headers: {} },
]

function renderReader() {
  return renderAt(
    <ReaderPage />,
    '/read/mangadex/chapter-1?manga=manga-1&title=Frieren&chapter=Chapter%201&lang=id',
    '/read/:source/:chapterId',
  )
}

describe('ReaderPage', () => {
  it('loads the first image eagerly and later images lazily', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(envelope(pages)))
    renderReader()

    const first = await screen.findByRole('img', { name: 'Frieren, halaman 1' })
    const second = screen.getByRole('img', { name: 'Frieren, halaman 2' })
    expect(first).toHaveAttribute('loading', 'eager')
    expect(first).toHaveAttribute('fetchpriority', 'high')
    expect(first).toHaveAttribute('width', '800')
    expect(second).toHaveAttribute('loading', 'lazy')
  })

  it('renders an actionable empty state', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(envelope([])))
    renderReader()

    expect(await screen.findByRole('heading', { name: 'Chapter ini belum memiliki gambar' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'Lihat chapter lain' })).toHaveAttribute('href', '/manga/mangadex/manga-1?lang=id')
  })
})
