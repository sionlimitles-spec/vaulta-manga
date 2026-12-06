import { expect, test } from '@playwright/test'
import { ReaderApp } from './pages/ReaderApp'
import { mockApi, mockSearchErrorRecovery } from './helpers/mockApi'

let consoleErrors: string[]

test.beforeEach(async ({ page }) => {
  consoleErrors = []
  page.on('console', (message) => {
    if (message.type() === 'error') consoleErrors.push(message.text())
  })
  page.on('pageerror', (error) => consoleErrors.push(error.message))
})

test.afterEach(() => {
  expect(consoleErrors).toEqual([])
})

test('validation, empty result, recent removal, and clear-all work', async ({ page }) => {
  await mockApi(page, { emptySearch: true })
  const app = new ReaderApp(page)
  await app.gotoSearch()

  await page.getByRole('button', { name: 'Cari manga', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Tulis judul manga')
  await expect(page.getByLabel('Judul manga')).toBeFocused()

  await app.search('Judul yang tidak ada')
  await expect(page.getByRole('heading', { name: 'Belum ada judul yang cocok' })).toBeVisible()
  await page.getByRole('button', { name: 'Hapus pencarian' }).click()
  await expect(page.getByText('Pencarian terakhir')).toBeVisible()

  await page.getByRole('button', { name: 'Hapus pencarian Judul yang tidak ada' }).click()
  await expect(page.getByText('Pencarian terakhir')).not.toBeVisible()

  await app.search('Judul lain')
  await page.getByRole('button', { name: 'Hapus pencarian' }).click()
  await page.getByRole('button', { name: 'Hapus semua' }).click()
  await expect(page.getByText('Pencarian terakhir')).not.toBeVisible()
})

test('server error keeps the query and retry recovers', async ({ page }) => {
  await mockApi(page)
  await mockSearchErrorRecovery(page)
  const app = new ReaderApp(page)
  await app.gotoSearch()
  await app.search('Frieren')

  await expect(page.getByText('Sumber sedang sibuk.')).toBeVisible()
  await expect(page.getByText('ID permintaan: req-e2e-retry')).toBeVisible()
  await expect(page.getByLabel('Judul manga')).toHaveValue('Frieren')
  await page.getByRole('button', { name: 'Coba muat lagi' }).click()
  await expect(page.getByRole('heading', { name: 'Frieren: Beyond Journey’s End', exact: true })).toBeVisible()
  consoleErrors = []
})

test('image failure offers retry and a direct image link', async ({ page }) => {
  await mockApi(page, { failFirstImage: true })
  const app = new ReaderApp(page)
  await app.gotoSearch()
  await app.search('Frieren')
  await page.getByRole('link', { name: /Sampul Frieren/ }).click()
  await page.getByRole('link', { name: /Chapter 1: Perjalanan berakhir/ }).click()

  await expect(page.getByText('Halaman 1 tidak dapat ditampilkan.')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Buka gambar langsung' })).toHaveAttribute('href', 'https://images.test/page-1.svg')
  await page.getByRole('button', { name: 'Muat ulang halaman' }).click()
  await expect(page.getByRole('img', { name: /Frieren: Beyond Journey’s End, halaman 1/ })).toBeVisible()
  consoleErrors = []
})

test('offline notice appears and clears without discarding content', async ({ page }) => {
  await mockApi(page)
  await page.goto('/')
  await page.evaluate(() => window.dispatchEvent(new Event('offline')))
  await expect(page.getByRole('alert')).toContainText('Anda sedang offline')
  await expect(page.getByLabel('Judul manga')).toBeVisible()
  await page.evaluate(() => window.dispatchEvent(new Event('online')))
  await expect(page.getByText(/Anda sedang offline/)).not.toBeVisible()
})

test('unknown route returns to search', async ({ page }) => {
  await mockApi(page)
  await page.goto('/alamat-yang-tidak-ada')
  await expect(page.getByRole('heading', { name: 'Halaman ini tidak ada' })).toBeVisible()
  await page.getByRole('link', { name: 'Kembali ke pencarian', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Judul apa yang ingin Anda baca?' })).toBeVisible()
})
