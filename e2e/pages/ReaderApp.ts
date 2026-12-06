import type { Page } from '@playwright/test'

export class ReaderApp {
  constructor(readonly page: Page) {}

  async gotoSearch() {
    await this.page.goto('/')
  }

  async search(query: string) {
    await this.page.getByLabel('Judul manga').fill(query)
    await this.page.getByRole('button', { name: 'Cari manga', exact: true }).click()
  }

  async gotoSources() {
    await this.page.goto('/sources')
  }
}
