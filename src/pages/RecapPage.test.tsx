import { screen } from '@testing-library/react'
import { RecapPage } from './RecapPage'
import { envelope, jsonResponse } from '../test/fixtures'
import { renderAt } from '../test/utils'

describe('RecapPage', () => {
  it('shows the wizard steps and provider configuration state', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      jsonResponse(
        envelope({ tts_configured: false, gemini_configured: true, sandbox_configured: true }),
      ),
    )
    renderAt(<RecapPage />, '/recap', '/recap')

    expect(screen.getByRole('heading', { name: 'Dari chapter ke video recap' })).toBeVisible()
    expect(screen.getByText('1. Chapter')).toBeVisible()
    expect(await screen.findByRole('heading', { name: '1. Pilih chapter sumber' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Cari manga' })).toBeEnabled()
  })

  it('shows a visible copyright and upload-risk notice in the page header', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(
      jsonResponse(
        envelope({ tts_configured: false, gemini_configured: true, sandbox_configured: true }),
      ),
    )
    renderAt(<RecapPage />, '/recap', '/recap')

    expect(
      await screen.findByText(/risiko unggah ditanggung Anda/i),
    ).toBeVisible()
  })
})
