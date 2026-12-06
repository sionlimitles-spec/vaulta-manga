import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { AppErrorBoundary } from './components/AppErrorBoundary'
import { AppShell } from './components/AppShell'
import { MangaDetailPage } from './pages/MangaDetailPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { ReaderPage } from './pages/ReaderPage'
import { SearchPage } from './pages/SearchPage'
import { SourcesPage } from './pages/SourcesPage'
import { RecapPage } from './pages/RecapPage'

export default function App() {
  return (
    <AppErrorBoundary>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<SearchPage />} />
            <Route path="search" element={<SearchPage />} />
            <Route path="sources" element={<SourcesPage />} />
            <Route path="recap" element={<RecapPage />} />
            <Route path="manga/:source/:mangaId" element={<MangaDetailPage />} />
            <Route path="read/:source/:chapterId" element={<ReaderPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppErrorBoundary>
  )
}
