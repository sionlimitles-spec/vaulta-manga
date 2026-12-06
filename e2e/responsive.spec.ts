import { expect, test } from '@playwright/test'
import { ReaderApp } from './pages/ReaderApp'
import { mockApi } from './helpers/mockApi'
import { expectNoHorizontalOverflow, expectTouchTargets } from './helpers/checks'

for (const width of [320, 375, 768, 1024, 1440]) {
  test(`layout and target sizes hold at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: width < 768 ? 800 : 1000 })
    await mockApi(page)
    const app = new ReaderApp(page)
    await app.gotoSearch()
    await app.search('Frieren')
    await expect(page.getByRole('heading', { name: 'Frieren: Beyond Journey’s End', exact: true })).toBeVisible()
    await expectNoHorizontalOverflow(page)
    await expectTouchTargets(page)

    await page.getByRole('link', { name: /Sampul Frieren/ }).click()
    await expect(page.getByRole('heading', { name: 'Daftar chapter' })).toBeVisible()
    await expectNoHorizontalOverflow(page)
  })
}

test('desktop and mobile visual evidence is captured in both themes', async ({ page }) => {
  await mockApi(page)
  const app = new ReaderApp(page)
  await app.gotoSearch()
  await app.search('Frieren')
  await expect(page.getByRole('heading', { name: 'Frieren: Beyond Journey’s End', exact: true })).toBeVisible()
  await page.screenshot({ path: 'test-results/visual/desktop-light.png', fullPage: true })

  await page.getByRole('button', { name: 'Pakai tema gelap' }).click()
  await page.screenshot({ path: 'test-results/visual/desktop-dark.png', fullPage: true })

  await page.setViewportSize({ width: 375, height: 812 })
  await page.getByRole('button', { name: 'Pakai tema terang' }).click()
  await page.screenshot({ path: 'test-results/visual/mobile-light.png', fullPage: true })
  await page.getByRole('link', { name: 'Sumber', exact: true }).last().click()
  await expect(page.getByRole('heading', { name: 'Sumber bacaan' })).toBeVisible()
  await expectNoHorizontalOverflow(page)
})
