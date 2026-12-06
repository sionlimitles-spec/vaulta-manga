import { ApiError, searchManga } from './api'
import { envelope, jsonResponse, searchResult } from '../test/fixtures'

describe('API client', () => {
  it('builds the search query and returns the envelope', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(envelope(searchResult)))

    const response = await searchManga({ source: 'mangadex', query: 'Frieren', lang: 'id', page: 2 })

    expect(response.data.items[0]?.title).toContain('Frieren')
    expect(fetchMock).toHaveBeenCalledWith(
      '/sources/mangadex/search?q=Frieren&lang=id&page=2&limit=20',
      expect.objectContaining({ headers: { Accept: 'application/json' } }),
    )
  })

  it('returns a structured upstream problem and request ID', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(
      jsonResponse({ detail: 'Semua sumber sedang tidak tersedia.', request_id: 'req-503' }, 503),
    )

    const promise = searchManga({ source: 'mangadex', query: 'Frieren', lang: 'id', page: 1 })
    await expect(promise).rejects.toMatchObject({
      status: 503,
      requestId: 'req-503',
      message: 'Semua sumber sedang tidak tersedia.',
    })
  })

  it('turns a network failure into an actionable error', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new TypeError('Network unavailable'))

    const promise = searchManga({ source: 'mangadex', query: 'Frieren', lang: 'id', page: 1 })
    await expect(promise).rejects.toBeInstanceOf(ApiError)
    await expect(promise).rejects.toThrow('Periksa koneksi')
  })
})
