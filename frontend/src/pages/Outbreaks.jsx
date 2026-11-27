import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Circle, CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import { BellRing, Crosshair, Info, MapPin, Radar, ShieldCheck, TrendingDown, TrendingUp } from 'lucide-react'
import { outbreaks as outbreaksApi, treatments as treatmentsApi } from '../api/endpoints'
import { readableError } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { ErrorBlock, LoadingBlock, Spinner } from '../components/ui'
import { RISK_STYLES, relativeTime } from '../utils/format'

const PUNJAB = [30.9, 75.85]
const LOCATION_KEY = 'cropdoc.location'
const DAY_OPTIONS = [7, 14, 30]
const RADIUS_OPTIONS = [10, 25, 50]
const STATUS_COLOURS = { outbreak: '#dc2626', isolated: '#f59e0b' }

function savedPlace() {
  try {
    return localStorage.getItem(LOCATION_KEY) || ''
  } catch {
    return ''
  }
}

/** Re-centre the map when the farm position becomes known. */
function Recenter({ center, zoom }) {
  const map = useMap()
  useEffect(() => {
    if (center) map.setView(center, zoom, { animate: true })
  }, [center, zoom, map])
  return null
}

export default function Outbreaks() {
  const { user } = useAuth()
  const [days, setDays] = useState(14)
  const [crop, setCrop] = useState('')
  const [crops, setCrops] = useState([])
  const [mapData, setMapData] = useState(null)
  const [mapError, setMapError] = useState(null)

  const [radius, setRadius] = useState(25)
  const [place, setPlace] = useState(() => savedPlace() || user?.farm_location || '')
  const [coords, setCoords] = useState(null)
  const [alerts, setAlerts] = useState(null)
  const [alertError, setAlertError] = useState(null)
  const [checking, setChecking] = useState(false)

  useEffect(() => {
    if (!place && user?.farm_location) setPlace(user.farm_location)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  const loadMap = useCallback(() => {
    setMapError(null)
    outbreaksApi
      .map({ days, crop: crop || undefined })
      .then(setMapData)
      .catch((error) => setMapError(readableError(error)))
  }, [days, crop])

  useEffect(loadMap, [loadMap])

  useEffect(() => {
    treatmentsApi.crops().then((data) => setCrops(data.crops.map((c) => c.crop))).catch(() => setCrops([]))
  }, [])

  const check = useCallback(
    async (position) => {
      setChecking(true)
      setAlertError(null)
      try {
        const params = position
          ? { latitude: position.latitude, longitude: position.longitude }
          : { location: place.trim() || undefined }
        const data = await outbreaksApi.alerts({ ...params, radius_km: radius, days })
        setAlerts(data)
        setCoords({ latitude: data.location.lat, longitude: data.location.lon })
      } catch (error) {
        setAlerts(null)
        setAlertError(readableError(error))
      } finally {
        setChecking(false)
      }
    },
    [place, radius, days],
  )

  const useGps = () => {
    if (!navigator.geolocation) {
      setAlertError('This browser cannot share your location. Type your village or town instead.')
      return
    }
    setChecking(true)
    navigator.geolocation.getCurrentPosition(
      (position) => check({ latitude: position.coords.latitude, longitude: position.coords.longitude }),
      () => {
        setChecking(false)
        setAlertError('Location permission was denied. Type your village or town instead.')
      },
      { timeout: 10000 },
    )
  }

  // Keep an open alert check in step with the radius / window controls.
  useEffect(() => {
    if (coords) check(coords)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [radius, days])

  const center = useMemo(() => (coords ? [coords.latitude, coords.longitude] : null), [coords])
  const clusters = mapData?.clusters || []

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6 lg:px-8">
      <div>
        <span className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-red-100 px-3 py-1 text-xs font-bold uppercase tracking-wide text-red-800">
          <Radar className="h-3.5 w-3.5" aria-hidden="true" /> Community early warning
        </span>
        <h1 className="font-display text-2xl font-bold text-slate-900 sm:text-3xl">Disease outbreaks near you</h1>
        <p className="mt-1 max-w-3xl text-sm text-slate-600">
          Every confident diagnosis with a location becomes an anonymous report. When farms close to each other
          report the same disease, it shows up here - so you can protect your crop before it reaches your field.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[22rem_minmax(0,1fr)]">
        {/* Alerts for my farm */}
        <section className="card-padded h-fit space-y-4">
          <h2 className="section-title"><BellRing className="h-4 w-4 text-leaf-600" aria-hidden="true" /> Check my farm</h2>
          <div>
            <label htmlFor="outbreak-place" className="label">Village / town</label>
            <div className="flex gap-2">
              <div className="relative flex-1">
                <MapPin className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input id="outbreak-place" className="input pl-9" placeholder="e.g. Ludhiana,IN" value={place}
                  onChange={(e) => setPlace(e.target.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && place.trim()) check(null) }} />
              </div>
              <button type="button" className="btn-secondary px-3" onClick={useGps} title="Use my GPS location" disabled={checking}>
                <Crosshair className="h-4 w-4" />
              </button>
            </div>
          </div>
          <div className="flex items-end gap-2">
            <div className="flex-1">
              <label htmlFor="outbreak-radius" className="label">Within</label>
              <select id="outbreak-radius" className="input" value={radius} onChange={(e) => setRadius(Number(e.target.value))}>
                {RADIUS_OPTIONS.map((r) => <option key={r} value={r}>{r} km</option>)}
              </select>
            </div>
            <button type="button" className="btn-primary" disabled={checking || !place.trim()} onClick={() => check(null)}>
              {checking ? <Spinner className="h-4 w-4" /> : <Radar className="h-4 w-4" />} Check
            </button>
          </div>

          {alertError && <p className="rounded-xl bg-red-50 p-3 text-sm text-red-800">{alertError}</p>}

          {alerts && (
            <div className="space-y-3">
              <p className="text-sm font-medium text-slate-800">{alerts.headline}</p>
              {alerts.weather_note && <p className="text-xs text-slate-500">{alerts.weather_note}</p>}
              {alerts.alerts.length === 0 ? (
                <p className="flex items-start gap-2 rounded-xl bg-leaf-50 p-3 text-sm text-leaf-900">
                  <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  All clear around you. Keep scouting - and scan with your location on so your neighbours are warned too.
                </p>
              ) : (
                <ul className="space-y-2.5">
                  {alerts.alerts.map((alert) => {
                    const style = RISK_STYLES[alert.pressure_level] || RISK_STYLES.Moderate
                    return (
                      <li key={alert.class_name} className="rounded-xl border border-slate-200 p-3">
                        <div className="flex items-start justify-between gap-2">
                          <Link to={`/treatments/${encodeURIComponent(alert.class_name)}`} className="font-semibold text-slate-900 hover:underline">
                            {alert.label}
                          </Link>
                          <span className={`badge shrink-0 ${style.bg} ${style.text}`}>
                            {alert.pressure_level} · {Math.round(alert.pressure_score)}
                          </span>
                        </div>
                        <p className="mt-1 text-xs text-slate-600">
                          {alert.reports} report{alert.reports === 1 ? '' : 's'} from {alert.farms} farm{alert.farms === 1 ? '' : 's'} ·
                          nearest ~{alert.nearest_km} km · last {relativeTime(alert.last_seen)}
                        </p>
                        {alert.weather_risk_level && (
                          <p className="mt-0.5 text-xs text-slate-600">Weather for spread here: <strong>{alert.weather_risk_level}</strong></p>
                        )}
                        {alert.prevention?.length > 0 && (
                          <ul className="mt-2 list-disc space-y-0.5 pl-4 text-xs text-slate-700">
                            {alert.prevention.map((tip) => <li key={tip}>{tip}</li>)}
                          </ul>
                        )}
                      </li>
                    )
                  })}
                </ul>
              )}
            </div>
          )}

          <p className="flex items-start gap-1.5 text-xs text-slate-500">
            <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            Score = nearby reports (closer, newer and more severe count more){alerts?.weather_used ? ' blended with your local weather' : ''}. Your own scans are not counted in your alerts.
          </p>
        </section>

        {/* Map */}
        <section className="card overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-4 py-3">
            <p className="text-sm font-semibold text-slate-800">
              {mapData ? `${mapData.outbreaks} outbreak${mapData.outbreaks === 1 ? '' : 's'} · ${mapData.reports_counted} reports` : 'Hotspot map'}
            </p>
            <div className="flex gap-2">
              <select aria-label="Crop" className="input w-auto py-1.5 text-sm" value={crop} onChange={(e) => setCrop(e.target.value)}>
                <option value="">All crops</option>
                {crops.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
              <select aria-label="Time window" className="input w-auto py-1.5 text-sm" value={days} onChange={(e) => setDays(Number(e.target.value))}>
                {DAY_OPTIONS.map((d) => <option key={d} value={d}>Last {d} days</option>)}
              </select>
            </div>
          </div>

          {mapError ? (
            <div className="p-4"><ErrorBlock message={mapError} onRetry={loadMap} /></div>
          ) : !mapData ? (
            <LoadingBlock label="Loading reports..." />
          ) : (
            <div className="relative isolate h-[28rem] sm:h-[34rem]">
              <MapContainer center={PUNJAB} zoom={8} scrollWheelZoom={false} className="h-full w-full">
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />
                <Recenter center={center} zoom={10} />
                {clusters.map((cluster) => (
                  <Circle key={`${cluster.class_name}-${cluster.lat}-${cluster.lon}`} center={[cluster.lat, cluster.lon]}
                    radius={cluster.radius_km * 1000}
                    pathOptions={{ color: STATUS_COLOURS[cluster.status], fillColor: STATUS_COLOURS[cluster.status], fillOpacity: 0.25, weight: 2 }}>
                    <Popup>
                      <strong>{cluster.label}</strong>
                      <br />
                      {cluster.status === 'outbreak' ? 'Outbreak' : 'Isolated report'}: {cluster.reports} report{cluster.reports === 1 ? '' : 's'}, {cluster.farms} farm{cluster.farms === 1 ? '' : 's'}
                      <br />
                      This week {cluster.reports_last_7_days} vs {cluster.reports_previous_7_days} the week before ({cluster.trend})
                      <br />
                      Last report {relativeTime(cluster.last_seen)}
                    </Popup>
                  </Circle>
                ))}
                {(mapData.mine || []).map((report) => (
                  <CircleMarker key={report.id} center={[report.lat, report.lon]} radius={6}
                    pathOptions={{ color: '#1d4ed8', fillColor: '#3b82f6', fillOpacity: 0.9, weight: 2 }}>
                    <Popup>
                      Your scan: <strong>{report.label}</strong>
                      <br />
                      {relativeTime(report.created_at)}
                      {!report.counted && <><br />Not shared: the diagnosis was not confident.</>}
                    </Popup>
                  </CircleMarker>
                ))}
                {center && (
                  <>
                    <Circle center={center} radius={radius * 1000} pathOptions={{ color: '#15803d', fill: false, dashArray: '6 6', weight: 2 }} />
                    <CircleMarker center={center} radius={7} pathOptions={{ color: '#ffffff', fillColor: '#15803d', fillOpacity: 1, weight: 3 }}>
                      <Popup>Your farm</Popup>
                    </CircleMarker>
                  </>
                )}
              </MapContainer>
              {clusters.length === 0 && (
                <div className="pointer-events-none absolute inset-x-4 top-4 z-[1000] rounded-xl bg-white/95 p-3 text-center text-sm text-slate-600 shadow">
                  No confident disease reports in the last {days} days{crop ? ` for ${crop}` : ''}.
                </div>
              )}
            </div>
          )}

          <div className="flex flex-wrap gap-x-5 gap-y-1.5 border-t border-slate-100 px-4 py-3 text-xs text-slate-600">
            <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-full bg-red-600/70" /> Outbreak (2+ farms within {mapData?.rules?.cluster_distance_km ?? 5} km)</span>
            <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-full bg-amber-500/70" /> Isolated report</span>
            <span className="flex items-center gap-1.5"><span className="h-3 w-3 rounded-full bg-blue-500" /> Your scans (only you see these)</span>
            <span className="flex items-center gap-1.5"><TrendingUp className="h-3.5 w-3.5" /><TrendingDown className="h-3.5 w-3.5" /> Trend = this week vs last</span>
          </div>
          <p className="border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
            Privacy: positions are rounded to about 2 km and no names are shown. Only confident diagnoses are counted,
            so one uncertain photo cannot raise a false alarm.
          </p>
        </section>
      </div>
    </div>
  )
}
