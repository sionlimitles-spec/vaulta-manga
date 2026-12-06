import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { AppShell } from './AppShell'

describe('AppShell', () => {
  it('switches and persists the selected theme', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<p>Konten uji</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )

    await user.click(screen.getByRole('button', { name: 'Pakai tema gelap' }))
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark')
    expect(window.localStorage.getItem('vaulta.theme')).toBe('dark')

    await user.click(screen.getByRole('button', { name: 'Pakai tema terang' }))
    expect(document.documentElement).toHaveAttribute('data-theme', 'light')
  })

  it('links navigation, API docs, and MangaDex attribution to real destinations', () => {
    render(
      <MemoryRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<p>Konten uji</p>} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )

    expect(screen.getAllByRole('link', { name: 'Cari' })[0]).toHaveAttribute('href', '/')
    expect(screen.getAllByRole('link', { name: 'Sumber' })[0]).toHaveAttribute('href', '/sources')
    expect(screen.getByRole('link', { name: 'API docs' })).toHaveAttribute('href', '/docs')
    expect(screen.getByRole('link', { name: 'Powered by MangaDex' })).toHaveAttribute('href', 'https://mangadex.org')
  })
})
