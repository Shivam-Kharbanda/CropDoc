import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { MessageCircle, Radar, ShieldCheck } from 'lucide-react'
import { outbreaks as outbreaksApi } from '../api/endpoints'
import { relativeTime } from '../utils/format'

const RADIUS_KM = 25
const DAYS = 14

function warningText(result, match, place) {
  const lines = [`CropDoc alert: ${result.label} found in my field${place ? ` near ${place}` : ''}.`]
  if (match) {
    lines.push(
      `${match.farms} other farm${match.farms === 1 ? ' has' : 's have'} reported it within ${RADIUS_KM} km in the last ${DAYS} days.`,
    )
  }
  lines.push(`Check your ${result.crop.toLowerCase()} plants now.`)
  const tip = result.recommendation?.prevention?.[0]
  if (tip) lines.push(`Tip: ${tip}`)
  return lines.join('\n')
}

/**
 * One diagnosis, put in its community context: are other farms nearby reporting the
 * same disease? Turns a private result into an early warning the farmer can pass on.
 */
export default function NearbyOutbreak({ result, position }) {
  const [alerts, setAlerts] = useState(null)
  const lat = position?.lat
  const lon = position?.lon

  useEffect(() => {
    setAlerts(null)
    if (lat == null || lon == null) return undefined
    let active = true
    outbreaksApi
      .alerts({ latitude: lat, longitude: lon, radius_km: RADIUS_KM, days: DAYS })
      .then((data) => active && setAlerts(data))
      .catch(() => active && setAlerts(null))
    return () => {
      active = false
    }
  }, [lat, lon, result.id])

  if (!alerts) return null

  const match = alerts.alerts.find((alert) => alert.class_name === result.class_name)
  const shared = result.saved && result.trust?.verdict === 'confident' && !result.low_confidence
  const whatsapp = `https://wa.me/?text=${encodeURIComponent(warningText(result, match, alerts.location?.name))}`

  return (
    <section
      className={`card-padded border ${match ? 'border-red-200 bg-red-50/60' : 'border-leaf-200 bg-leaf-50/60'}`}
      aria-labelledby="nearby-title"
    >
      <h3 id="nearby-title" className="section-title">
        {match ? (
          <Radar className="h-4 w-4 text-red-600" aria-hidden="true" />
        ) : (
          <ShieldCheck className="h-4 w-4 text-leaf-600" aria-hidden="true" />
        )}
        {match ? 'Spreading near you' : 'First report near you'}
      </h3>

      <p className="mt-2 text-sm text-slate-700">
        {match ? (
          <>
            <strong>
              {match.reports} report{match.reports === 1 ? '' : 's'} from {match.farms} other farm
              {match.farms === 1 ? '' : 's'}
            </strong>{' '}
            within {RADIUS_KM} km in the last {DAYS} days (nearest about {match.nearest_km} km, last{' '}
            {relativeTime(match.last_seen)}). Treat early and protect the healthy plants.
          </>
        ) : (
          <>No other farm within {RADIUS_KM} km has reported {result.disease} in the last {DAYS} days.</>
        )}
      </p>
      <p className="mt-1.5 text-xs text-slate-500">
        {shared
          ? 'Your scan now warns farms nearby (its position is rounded to about 2 km; your name is never shown).'
          : result.saved
            ? 'This scan is not shared on the outbreak map because the diagnosis was not certain enough.'
            : 'Sign in before scanning so your report can warn farms nearby.'}
      </p>

      <div className="mt-3 flex flex-wrap gap-2">
        <a href={whatsapp} target="_blank" rel="noopener noreferrer" className="btn-primary px-3 py-1.5 text-sm">
          <MessageCircle className="h-4 w-4" aria-hidden="true" />
          Warn neighbours on WhatsApp
        </a>
        <Link to="/outbreaks" className="btn-secondary px-3 py-1.5 text-sm">
          <Radar className="h-4 w-4" aria-hidden="true" />
          Outbreak map
        </Link>
      </div>
    </section>
  )
}
