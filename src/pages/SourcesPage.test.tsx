import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { SourcesPage } from './SourcesPage'
import { envelope, jsonResponse, sources } from '../test/fixtures'
import { renderAt } from '../test/utils'

describe('SourcesPage', () => {
  it('checks health on demand and shows measured latency', async () => {
    const user = userEvent.setup()
    const healthySource = {
      ...sources[0]!,
      status: 'healthy',
      checked_at: '2026-01-01T00:00:00Z',
      latency_ms: 82.4,
    }
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse(envelope(sources)))
      .mockResolvedValueOnce(
        jsonResponse(envelope({ status: 'healthy', sources: [healthySource], checked_at: '2026-01-01T00:00:00Z' })),
      )
    renderAt(<SourcesPage />, '/sources', '/sources')

    expect(await screen.findByText('Belum diperiksa')).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Periksa semua sumber' }))

    expect(await screen.findByText('Sehat')).toBeVisible()
    expect(screen.getByText('82 ms')).toBeVisible()
    expect(screen.getByRole('link', { name: 'Powered by MangaDex' })).toHaveAttribute('href', 'https://mangadex.org')
  })

  it('retains source data when the health probe fails', async () => {
    const user = userEvent.setup()
    vi.spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(jsonResponse(envelope(sources)))
      .mockResolvedValueOnce(jsonResponse({ detail: 'Probe timeout.', request_id: 'req-health' }, 504))
    renderAt(<SourcesPage />, '/sources', '/sources')

    await screen.findByRole('heading', { name: 'MangaDex' })
    await user.click(screen.getByRole('button', { name: 'Periksa semua sumber' }))

    expect(await screen.findByText(/Pemeriksaan terakhir gagal/)).toHaveTextContent('Probe timeout.')
    expect(screen.getByRole('heading', { name: 'MangaDex' })).toBeVisible()
  })
})
