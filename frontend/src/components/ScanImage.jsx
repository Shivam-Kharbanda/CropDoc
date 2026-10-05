import { useEffect, useState } from 'react'
import { Leaf } from 'lucide-react'
import { history as historyApi } from '../api/endpoints'

/**
 * The stored photo of a scan. The image endpoint requires the bearer token, so
 * the bytes are fetched through axios and shown via a short-lived object URL.
 */
export default function ScanImage({ scanId, alt = '', className = '', iconClassName = 'h-6 w-6' }) {
  const [url, setUrl] = useState(null)
  const [state, setState] = useState('loading')

  useEffect(() => {
    let objectUrl = null
    let cancelled = false
    setUrl(null)
    setState('loading')

    historyApi
      .image(scanId)
      .then((blob) => {
        if (cancelled) return
        objectUrl = URL.createObjectURL(blob)
        setUrl(objectUrl)
        setState('ready')
      })
      .catch(() => {
        // 404 = the scan was saved without a photo (uploads disabled on the server).
        if (!cancelled) setState('missing')
      })

    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [scanId])

  if (state === 'ready') return <img src={url} alt={alt} className={className} />

  return (
    <div
      className={`flex items-center justify-center bg-slate-100 text-slate-300 ${state === 'loading' ? 'animate-pulse' : ''} ${className}`}
      role={alt ? 'img' : undefined}
      aria-label={alt || undefined}
    >
      <Leaf className={iconClassName} aria-hidden="true" />
    </div>
  )
}
