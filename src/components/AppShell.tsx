import { BookOpen } from '@phosphor-icons/react/dist/csr/BookOpen'
import { Compass } from '@phosphor-icons/react/dist/csr/Compass'
import { FilmSlate } from '@phosphor-icons/react/dist/csr/FilmSlate'
import { Moon } from '@phosphor-icons/react/dist/csr/Moon'
import { Sun } from '@phosphor-icons/react/dist/csr/Sun'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { useOnlineStatus } from '../hooks/useOnlineStatus'

type Theme = 'light' | 'dark'

function initialTheme(): Theme {
  try {
    return localStorage.getItem('vaulta.theme') === 'dark' ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

export function AppShell() {
  const [theme, setTheme] = useState<Theme>(initialTheme)
  const online = useOnlineStatus()

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    document.documentElement.style.colorScheme = theme
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', theme === 'dark' ? '#1d1a17' : '#f6f0e7')
    try {
      localStorage.setItem('vaulta.theme', theme)
    } catch {
      // The selected theme still applies when storage is unavailable.
    }
  }, [theme])

  const themeLabel = theme === 'light' ? 'Pakai tema gelap' : 'Pakai tema terang'
  const ThemeIcon = theme === 'light' ? Moon : Sun

  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Lewati ke konten
      </a>
      <header className="site-header">
        <div className="header-inner">
          <Link className="brand" to="/" aria-label="Vaulta, kembali ke pencarian">
            <BookOpen size={29} weight="duotone" aria-hidden="true" />
            <span>
              <strong>vaulta</strong>
              <small>Rak baca lintas sumber</small>
            </span>
          </Link>

          <nav className="desktop-nav" aria-label="Navigasi utama">
            <NavLink to="/" end>
              Cari
            </NavLink>
            <NavLink to="/recap">Recap</NavLink>
            <NavLink to="/sources">Sumber</NavLink>
          </nav>

          <div className="header-actions">
            <a className="docs-link" href="/docs" target="_blank" rel="noreferrer">
              API docs
            </a>
            <button
              className="icon-button"
              type="button"
              aria-label={themeLabel}
              title={themeLabel}
              onClick={() => setTheme((current) => (current === 'light' ? 'dark' : 'light'))}
            >
              <ThemeIcon size={21} aria-hidden="true" />
            </button>
          </div>
        </div>
      </header>

      {!online ? (
        <div className="offline-banner" role="alert">
          Anda sedang offline. Konten yang sudah terbuka tetap tersedia, tetapi permintaan baru memerlukan koneksi.
        </div>
      ) : null}

      <main id="main-content" className="main-content">
        <Outlet />
      </main>

      <footer className="site-footer">
        <p>Data dan gambar manga tetap menjadi milik pemegang hak serta penyedia sumber masing-masing.</p>
        <a href="https://mangadex.org" target="_blank" rel="noreferrer">
          Powered by MangaDex
        </a>
      </footer>

      <nav className="mobile-nav" aria-label="Navigasi utama seluler">
        <NavLink to="/" end>
          <Compass size={21} aria-hidden="true" />
          <span>Cari</span>
        </NavLink>
        <NavLink to="/recap">
          <FilmSlate size={21} aria-hidden="true" />
          <span>Recap</span>
        </NavLink>
        <NavLink to="/sources">
          <BookOpen size={21} aria-hidden="true" />
          <span>Sumber</span>
        </NavLink>
      </nav>
    </div>
  )
}
