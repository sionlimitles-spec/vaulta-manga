import { expect } from '@playwright/test'
import type { Page } from '@playwright/test'

export async function expectNoHorizontalOverflow(page: Page) {
  const dimensions = await page.evaluate(() => ({
    content: document.documentElement.scrollWidth,
    viewport: window.innerWidth,
  }))
  expect(dimensions.content).toBeLessThanOrEqual(dimensions.viewport + 1)
}

export async function expectTouchTargets(page: Page) {
  const undersized = await page.evaluate(() => {
    const controls = Array.from(
      document.querySelectorAll<HTMLElement>('a[href], button:not([disabled]), input[type="search"], select, .segmented-control label'),
    )
    return controls
      .filter((element) => {
        const style = getComputedStyle(element)
        return style.display !== 'none' && style.visibility !== 'hidden' && element.getBoundingClientRect().width > 1
      })
      .map((element) => ({
        name: element.textContent?.trim() || element.getAttribute('aria-label') || element.tagName,
        width: element.getBoundingClientRect().width,
        height: element.getBoundingClientRect().height,
      }))
      .filter((rect) => rect.width < 44 || rect.height < 44)
  })
  expect(undersized).toEqual([])
}
