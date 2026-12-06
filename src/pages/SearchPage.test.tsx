import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { SearchPage } from './SearchPage'
import { renderAt } from '../test/utils'
import { envelope, jsonResponse, searchResult } from '../test/fixtures'

function renderSearch() {
  return renderAt(<SearchPage />, '/', '/')
}

describe('SearchPage', () => {
  it('keeps validation inline when the query is empty', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.spyOn(globalThis, 'fetch')
    renderSearch()

    await user.click(screen.getByRole('button', { name: 'Cari manga' }))

    expect(screen.getByRole('alert')).toHaveTextContent('Tulis judul manga')
    expect(screen.getByLabelText('Judul manga')).toHaveFocus()
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it('submits a query and links a real result to its detail', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(envelope(searchResult)))
    renderSearch()

    await user.type(screen.getByLabelText('Judul manga'), 'Frieren')
    await user.click(screen.getByRole('button', { name: 'Cari manga' }))
    await waitFor(() => expect(fetchMock).toHaveBeenCalled())

    expect(await screen.findByRole('heading', { name: 'Frieren: Beyond Journey’s End' })).toBeVisible()
    expect(screen.getByRole('link', { name: /Sampul Frieren/ }).getAttribute('href')).toBe('/manga/mangadex/manga-1?lang=id')
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining('q=Frieren'),
      expect.anything(),
    )
  })

  it('shows an empty result with a way back', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      jsonResponse(envelope({ ...searchResult, items: [], total: 0 })),
    )
    renderSearch()

    await user.type(screen.getByLabelText('Judul manga'), 'Judul yang tidak ada')
    await user.click(screen.getByRole('button', { name: 'Cari manga' }))

    expect(await screen.findByRole('heading', { name: 'Belum ada judul yang cocok' })).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Hapus pencarian' }))
    expect(screen.getByRole('heading', { name: 'Judul apa yang ingin Anda baca?' })).toBeVisible()
    expect(screen.getByText('Pencarian terakhir')).toBeVisible()
  })

  it('keeps the query available after an error and retries', async () => {
    const user = userEvent.setup()
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse({ detail: 'Sumber sedang sibuk.', request_id: 'req-retry' }, 503))
      .mockResolvedValueOnce(jsonResponse(envelope(searchResult)))
    renderSearch()

    await user.type(screen.getByLabelText('Judul manga'), 'Frieren')
    await user.click(screen.getByRole('button', { name: 'Cari manga' }))

    expect(await screen.findByText('Sumber sedang sibuk.')).toBeVisible()
    expect(screen.getByText('ID permintaan: req-retry')).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Coba muat lagi' }))
    expect(await screen.findByRole('heading', { name: 'Frieren: Beyond Journey’s End' })).toBeVisible()
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('changes language and disables sources that do not support it', async () => {
    const user = userEvent.setup()
    renderSearch()

    await user.click(screen.getByLabelText('English'))

    expect(screen.getByRole('option', { name: /Nyora/ })).toBeDisabled()
    expect(screen.getByRole('option', { name: /Komiku/ })).toBeDisabled()
  })

  it('explains which source answered after fallback', async () => {
    const user = userEvent.setup()
    const response = envelope(searchResult)
    response.meta = { ...response.meta, fallback_used: true, resolved_source: 'nyora' }
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(response))
    renderSearch()

    await user.type(screen.getByLabelText('Judul manga'), 'Frieren')
    await user.click(screen.getByRole('button', { name: 'Cari manga' }))

    await waitFor(() => expect(screen.getByText(/Hasil ini berasal dari/)).toHaveTextContent('Nyora'))
  })
})
