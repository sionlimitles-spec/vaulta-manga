import { Link } from 'react-router-dom'
import { useDocumentTitle } from '../hooks/useDocumentTitle'

export function NotFoundPage() {
  useDocumentTitle('Halaman tidak ditemukan di Vaulta')
  return (
    <section className="state-panel empty-state not-found-page">
      <p className="section-kicker">404</p>
      <h1>Halaman ini tidak ada</h1>
      <p>Alamat mungkin berubah atau chapter sudah tidak tersedia di sumber tersebut.</p>
      <Link className="button button-primary" to="/">Kembali ke pencarian</Link>
    </section>
  )
}
