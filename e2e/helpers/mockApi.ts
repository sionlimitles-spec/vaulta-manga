import type { Page } from '@playwright/test'
import { detail, envelope, manga, searchResult, sources } from '../../src/test/fixtures'

export interface MockOptions {
  emptySearch?: boolean
  failFirstSearch?: boolean
  failFirstImage?: boolean
}

export async function mockApi(page: Page, options: MockOptions = {}) {
  let searchAttempts = 0
  let failedPageImage = false

  await page.context().route('**/*', async (route) => {
    const url = new URL(route.request().url())

    if (url.origin === 'http://127.0.0.1:4173') {
      if (url.pathname === '/sources') {
        return route.fulfill({ json: envelope(sources) })
      }
      if (url.pathname === '/sources/health') {
        return route.fulfill({
          json: envelope({
            status: 'healthy',
            checked_at: '2026-01-01T00:00:00Z',
            sources: [
              {
                ...sources[0],
                status: 'healthy',
                checked_at: '2026-01-01T00:00:00Z',
                latency_ms: 82.4,
              },
            ],
          }),
        })
      }
      if (url.pathname === '/sources/mangadex/search') {
        searchAttempts += 1
        if (options.failFirstSearch && searchAttempts === 1) {
          return route.fulfill({
            status: 503,
            json: { detail: 'Semua sumber sedang tidak tersedia.', request_id: 'req-e2e-retry' },
          })
        }
        const result = options.emptySearch ? { ...searchResult, items: [], total: 0 } : searchResult
        return route.fulfill({ json: envelope(result) })
      }
      if (url.pathname === '/sources/mangadex/manga/manga-1') {
        return route.fulfill({ json: envelope(detail) })
      }
      if (url.pathname === '/sources/mangadex/chapters/chapter-1/pages') {
        return route.fulfill({
          json: envelope([
            { index: 0, url: 'https://images.test/page-1.svg', width: 800, height: 1200, headers: {} },
            { index: 1, url: 'https://images.test/page-2.svg', width: 800, height: 1200, headers: {} },
          ]),
        })
      }
      if (url.pathname === '/docs') {
        return route.fulfill({ contentType: 'text/html', body: '<title>Vaulta API</title><h1>API docs</h1>' })
      }
    }

    if (url.origin === 'https://images.test') {
      if (options.failFirstImage && url.pathname === '/page-1.svg' && !failedPageImage) {
        failedPageImage = true
        return route.fulfill({ status: 404, body: 'Missing' })
      }
      return route.fulfill({
        contentType: 'image/svg+xml',
        body: '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="1200"><rect width="800" height="1200" fill="#ecd5c8"/><text x="50%" y="50%" text-anchor="middle" fill="#2d241f" font-family="serif" font-size="42">Test image</text></svg>',
      })
    }

    if (url.origin === 'https://mangadex.org') {
      return route.fulfill({ contentType: 'text/html', body: '<title>MangaDex</title><h1>MangaDex</h1>' })
    }

    return route.continue()
  })
}

export async function mockSearchErrorRecovery(page: Page) {
  let attempts = 0
  await page.route('**/sources/mangadex/search?**', (route) => {
    attempts += 1
    if (attempts === 1) {
      return route.fulfill({
        status: 503,
        json: { detail: 'Sumber sedang sibuk.', request_id: 'req-e2e-retry' },
      })
    }
    return route.fulfill({ json: envelope({ ...searchResult, items: [manga] }) })
  })
}
