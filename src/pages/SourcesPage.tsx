import { ArrowSquareOut } from '@phosphor-icons/react/dist/csr/ArrowSquareOut'
import { CheckCircle } from '@phosphor-icons/react/dist/csr/CheckCircle'
import { Heartbeat } from '@phosphor-icons/react/dist/csr/Heartbeat'
import { Warning } from '@phosphor-icons/react/dist/csr/Warning'
import { XCircle } from '@phosphor-icons/react/dist/csr/XCircle'
import { useState } from 'react'
import { ErrorState, LoadingGrid } from '../components/States'
import { useDocumentTitle } from '../hooks/useDocumentTitle'
import { useRequest } from '../hooks/useRequest'
import { checkSourceHealth, getSources } from '../lib/api'
import { formatLanguage } from '../lib/format'
import type { SourceHealth, SourceInfo } from '../types/api'

function healthFor(source: SourceInfo, report: SourceInfo[]): SourceHealth {
  const reported = report.find((item) => item.id === source.id) ?? source
  if (reported.health) return reported.health
  return {
    status: reported.status ?? 'degraded',
    latency_ms: reported.latency_ms ?? null,
    checked_at: reported.checked_at ?? null,
    reason: reported.reason ?? null,
  }
}

function HealthLabel({ health }: { health: SourceHealth }) {
  if (!health.checked_at) {
    return <span className="health-label health-degraded"><Warning size={18} aria-hidden="true" />Belum diperiksa</span>
  }
  if (health.status === 'healthy') {
    return <span className="health-label health-healthy"><CheckCircle size={18} aria-hidden="true" />Sehat</span>
  }
  if (health.status === 'down') {
    return <span className="health-label health-down"><XCircle size={18} aria-hidden="true" />Tidak aktif</span>
  }
  return <span className="health-label health-degraded"><Warning size={18} aria-hidden="true" />Terbatas</span>
}

export function SourcesPage() {
  const [probeRevision, setProbeRevision] = useState(0)
  const sourcesRequest = useRequest('sources', (signal) => getSources(signal))
  const healthRequest = useRequest(
    `health-${probeRevision}`,
    (signal) => checkSourceHealth(signal),
    probeRevision > 0,
  )
  useDocumentTitle('Status sumber di Vaulta')

  const report = healthRequest.state.status === 'success' ? healthRequest.state.data.data.sources : []
  const probing = healthRequest.state.status === 'loading'

  return (
    <div className="sources-page">
      <section className="sources-intro">
        <p className="section-kicker">Kondisi integrasi</p>
        <h1>Sumber bacaan</h1>
        <p>Periksa bahasa, status, dan atribusi setiap adapter. Scraper lokal ditandai experimental karena struktur situsnya dapat berubah.</p>
        <button className="button button-primary" type="button" disabled={probing} onClick={() => setProbeRevision((value) => value + 1)}>
          <Heartbeat size={21} aria-hidden="true" />
          {probing ? 'Memeriksa semua sumber' : 'Periksa semua sumber'}
        </button>
      </section>

      {healthRequest.state.status === 'error' ? (
        <div className="inline-notice inline-notice-warning" role="alert">
          Pemeriksaan terakhir gagal. Status sebelumnya tetap ditampilkan. {healthRequest.state.error.message}
        </div>
      ) : null}

      {sourcesRequest.state.status === 'loading' ? <LoadingGrid label="Memuat daftar sumber" /> : null}
      {sourcesRequest.state.status === 'error' ? (
        <ErrorState error={sourcesRequest.state.error} onRetry={sourcesRequest.retry} />
      ) : null}

      {sourcesRequest.state.status === 'success' && sourcesRequest.state.data.data.length === 0 ? (
        <section className="state-panel empty-state">
          <h2>Belum ada sumber terdaftar</h2>
          <p>Periksa konfigurasi registry backend, lalu muat ulang halaman ini.</p>
        </section>
      ) : null}

      {sourcesRequest.state.status === 'success' && sourcesRequest.state.data.data.length > 0 ? (
        <div className="source-list" aria-live="polite" aria-busy={probing}>
          {sourcesRequest.state.data.data.map((source) => {
            const health = healthFor(source, report)
            return (
              <article className="source-row" key={source.id}>
                <div className="source-row-heading">
                  <div>
                    <h2>{source.name}</h2>
                    <code>{source.id}</code>
                  </div>
                  <HealthLabel health={health} />
                </div>
                <dl className="source-facts">
                  <div>
                    <dt>Bahasa</dt>
                    <dd>{source.languages.map(formatLanguage).join(', ')}</dd>
                  </div>
                  <div>
                    <dt>Mode</dt>
                    <dd>{source.experimental ? 'Experimental' : 'Stabil'}</dd>
                  </div>
                  {health.latency_ms !== null && health.checked_at ? (
                    <div>
                      <dt>Latensi</dt>
                      <dd>{Math.round(health.latency_ms)} ms</dd>
                    </div>
                  ) : null}
                </dl>
                {health.reason ? <p className="source-reason">{health.reason}</p> : null}
                {source.attribution ? (
                  <a className="text-link" href={source.attribution.url} target="_blank" rel="noreferrer">
                    {source.attribution.text}
                    <ArrowSquareOut size={16} aria-hidden="true" />
                  </a>
                ) : null}
              </article>
            )
          })}
        </div>
      ) : null}
    </div>
  )
}
