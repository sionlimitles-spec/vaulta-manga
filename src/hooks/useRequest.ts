import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../lib/api'

export type RequestState<T> =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'success'; data: T }
  | { status: 'error'; error: ApiError }

export function useRequest<T>(
  key: string,
  loader: (signal: AbortSignal) => Promise<T>,
  enabled = true,
) {
  const loaderRef = useRef(loader)
  const [revision, setRevision] = useState(0)
  const [state, setState] = useState<RequestState<T>>({ status: 'idle' })

  useEffect(() => {
    loaderRef.current = loader
  }, [loader])

  useEffect(() => {
    let active = true

    if (!enabled) {
      const timer = window.setTimeout(() => {
        if (active) setState({ status: 'idle' })
      }, 0)
      return () => {
        active = false
        window.clearTimeout(timer)
      }
    }

    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      if (active) setState({ status: 'loading' })
    }, 0)

    loaderRef.current(controller.signal).then(
      (data) => {
        window.clearTimeout(timer)
        if (active) setState({ status: 'success', data })
      },
      (error: unknown) => {
        window.clearTimeout(timer)
        if (!active || (error instanceof DOMException && error.name === 'AbortError')) return
        setState({
          status: 'error',
          error: error instanceof ApiError ? error : new ApiError('Respons tidak dapat diproses.', 0),
        })
      },
    )

    return () => {
      active = false
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [enabled, key, revision])

  const retry = useCallback(() => setRevision((value) => value + 1), [])
  return { state, retry }
}

export function useDelayedVisibility(active: boolean, delay = 200) {
  const [visible, setVisible] = useState(false)

  useEffect(() => {
    const timer = window.setTimeout(() => setVisible(active), active ? delay : 0)
    return () => window.clearTimeout(timer)
  }, [active, delay])

  return visible
}
