import { Component } from 'react'
import type { ErrorInfo, ReactNode } from 'react'

interface Props {
  children: ReactNode
}

interface State {
  failed: boolean
}

export class AppErrorBoundary extends Component<Props, State> {
  state: State = { failed: false }

  static getDerivedStateFromError(): State {
    return { failed: true }
  }

  componentDidCatch(_error: Error, _info: ErrorInfo) {
    // The fallback keeps recovery available without exposing runtime details.
  }

  render() {
    if (this.state.failed) {
      return (
        <main className="fatal-error" id="main-content">
          <h1>Tampilan tidak dapat dimuat</h1>
          <p>Muat ulang halaman untuk memulai dari state yang bersih.</p>
          <button className="button button-primary" type="button" onClick={() => window.location.reload()}>
            Muat ulang Vaulta
          </button>
        </main>
      )
    }
    return this.props.children
  }
}
