import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MangaDetailPage } from './MangaDetailPage'
import { detail, envelope, jsonResponse } from '../test/fixtures'
import { renderAt } from '../test/utils'

describe('MangaDetailPage', () => {
  it('renders metadata and creates chapter reading links', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(envelope(detail)))
    renderAt(<MangaDetailPage />, '/manga/mangadex/manga-1?lang=id', '/manga/:source/:mangaId')

    expect(await screen.findByRole('heading', { name: 'Frieren: Beyond Journey’s End', level: 1 })).toBeVisible()
    expect(screen.getByText('Kanehito Yamada, Tsukasa Abe')).toBeVisible()
    expect(screen.getByRole('link', { name: /Chapter 1: Perjalanan berakhir/ }).getAttribute('href')).toContain('/read/mangadex/chapter-1')
    expect(screen.getByText('1 Jan 2026')).toBeVisible()
  })

  it('changes chapter order through the URL', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => jsonResponse(envelope(detail)))
    renderAt(<MangaDetailPage />, '/manga/mangadex/manga-1?lang=id', '/manga/:source/:mangaId')

    await screen.findByRole('heading', { name: 'Daftar chapter' })
    await user.selectOptions(screen.getByLabelText('Urutan'), 'desc')

    expect(await screen.findByDisplayValue('Terbaru lebih dulu')).toBeVisible()
  })

  it('offers another language when no chapter matches', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      jsonResponse(envelope({ ...detail, chapters: [], chapter_pagination: { ...detail.chapter_pagination, total: 0 } })),
    )
    renderAt(<MangaDetailPage />, '/manga/mangadex/manga-1?lang=en', '/manga/:source/:mangaId')

    expect(await screen.findByRole('heading', { name: 'Chapter untuk bahasa ini belum tersedia' })).toBeVisible()
    expect(screen.getByText('Coba bahasa lain atau periksa kembali nanti.')).toBeVisible()
  })
})
