import { expect, test } from '@playwright/test'
import { ReaderApp } from './pages/ReaderApp'
import { mockApi } from './helpers/mockApi'
import { expectNoHorizontalOverflow } from './helpers/checks'

let consoleErrors: string[]

test.beforeEach(async ({ page }) => {
  consoleErrors = []
  page.on('console', (message) => {
    if (message.type() === 'error') consoleErrors.push(message.text())
  })
  page.on('pageerror', (error) => consoleErrors.push(error.message))
  await mockApi(page)
})

test.afterEach(() => {
  expect(consoleErrors).toEqual([])
})

test('search to detail to reader to chapter list works without console errors', async ({ page }) => {
  const app = new ReaderApp(page)
  await app.gotoSearch()
  await app.search('Frieren')

  await expect(page.getByRole('heading', { name: 'Frieren: Beyond Journey’s End', exact: true })).toBeVisible()
  await page.getByRole('link', { name: /Sampul Frieren/ }).click()

  await expect(page).toHaveURL(/\/manga\/mangadex\/manga-1/)
  await expect(page.getByRole('heading', { name: 'Daftar chapter' })).toBeVisible()
  await page.getByRole('link', { name: /Chapter 1: Perjalanan berakhir/ }).click()

  await expect(page).toHaveURL(/\/read\/mangadex\/chapter-1/)
  await expect(page.getByRole('img', { name: /Frieren: Beyond Journey’s End, halaman 1/ })).toBeVisible()
  await expect(page.getByRole('img', { name: /Frieren: Beyond Journey’s End, halaman 2/ })).toBeVisible()
  await page.getByRole('link', { name: 'Daftar chapter', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Daftar chapter' })).toBeVisible()
  await expectNoHorizontalOverflow(page)
})

test('source navigation, health check, theme, and docs are functional', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('link', { name: 'Sumber', exact: true }).first().click()
  await expect(page.getByRole('heading', { name: 'Sumber bacaan' })).toBeVisible()
  await page.getByRole('button', { name: 'Periksa semua sumber' }).click()
  await expect(page.getByText('Sehat')).toBeVisible()
  await expect(page.getByText('82 ms')).toBeVisible()

  await page.getByRole('button', { name: 'Pakai tema gelap' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.getByRole('button', { name: 'Pakai tema terang' }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'light')

  const docsPromise = page.context().waitForEvent('page')
  await page.getByRole('link', { name: 'API docs' }).click()
  const docs = await docsPromise
  await docs.waitForLoadState()
  await expect(docs.getByRole('heading', { name: 'API docs' })).toBeVisible()
  await docs.close()

  await page.getByRole('link', { name: 'Cari', exact: true }).first().click()
  await expect(page.getByRole('heading', { name: 'Judul apa yang ingin Anda baca?' })).toBeVisible()
})

test('chapter ordering and English filter update real controls', async ({ page }) => {
  const app = new ReaderApp(page)
  await app.gotoSearch()
  await page.getByLabel('English').check()
  await expect(page.getByRole('option', { name: /Nyora/ })).toBeDisabled()
  await app.search('Frieren')
  await page.getByRole('link', { name: /Sampul Frieren/ }).click()
  await page.getByLabel('Urutan').selectOption('desc')
  await expect(page.getByLabel('Urutan')).toHaveValue('desc')
})

test('keyboard focus and brand recovery work', async ({ page }) => {
  await page.goto('/')
  await page.keyboard.press('Tab')
  await expect(page.getByRole('link', { name: 'Lewati ke konten' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.locator('#main-content')).toBeVisible()

  await page.getByLabel('Judul manga').focus()
  await page.keyboard.type('Frieren')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Frieren: Beyond Journey’s End', exact: true })).toBeVisible()

  await page.getByRole('link', { name: 'Vaulta, kembali ke pencarian' }).click()
  await expect(page.getByRole('heading', { name: 'Judul apa yang ingin Anda baca?' })).toBeVisible()
})
