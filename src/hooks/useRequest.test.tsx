import { render, screen } from '@testing-library/react'
import { useRequest } from './useRequest'
import { searchManga } from '../lib/api'
import { envelope, jsonResponse, searchResult } from '../test/fixtures'

function Harness({ value }: { value: string }) {
  const { state } = useRequest(
    value,
    (signal) => searchManga({ source: 'mangadex', query: value, lang: 'id', page: 1, signal }),
  )
  if (state.status === 'success') return <p>Berhasil: {state.data.data.items[0]?.title}</p>
  if (state.status === 'error') return <p>Gagal: {state.error.message}</p>
  return <p>{state.status}</p>
}

describe('useRequest with API', () => {
  it('resolves the API envelope', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(envelope(searchResult)))
    render(<Harness value="Frieren" />)
    expect(await screen.findByText(/Berhasil: Frieren/)).toBeVisible()
  })
})
