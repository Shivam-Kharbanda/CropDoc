import { useCallback, useEffect, useState } from 'react'
import { CloudOff, CloudSun, Crosshair, Droplets, MapPin, Search, Thermometer, Wind } from 'lucide-react'
import { detection, treatments as treatmentsApi, weather as weatherApi } from '../api/endpoints'
import { readableError } from '../api/client'
import SpreadRiskPanel from '../components/SpreadRiskPanel'
import { EmptyState, LoadingBlock, Spinner } from '../components/ui'
import { PageHero } from '../components/Decor'
import { useToast } from '../context/ToastContext'
import { SEVERITY_LEVELS, formatDate, weatherIconUrl } from '../utils/format'

const LOCATION_KEY = 'cropdoc.location'

export default function Weather() {
  const toast = useToast()

  const [configured, setConfigured] = useState(null)
  const [location, setLocation] = useState(() => localStorage.getItem(LOCATION_KEY) || '')
  const [coords, setCoords] = useState(null)
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const [diseases, setDiseases] = useState([])
  const [selectedClass, setSelectedClass] = useState('')
  const [severity, setSeverity] = useState('Moderate')
  const [risk, setRisk] = useState(null)
  const [riskLoading, setRiskLoading] = useState(false)

  // Is the OpenWeather key configured on the server?
  useEffect(() => {
    weatherApi
      .status()
      .then((status) => setConfigured(status.configured))
      .catch(() => setConfigured(false))
  }, [])

  // Populate the disease selector, preferring the classes the model actually knows.
  useEffect(() => {
    async function loadDiseases() {
      try {
        const modelClasses = await detection.classes()
        if (modelClasses?.classes?.length) {
          setDiseases(
            modelClasses.classes
              .filter((item) => item.has_treatment_entry && item.pathogen_type !== 'none')
              .map((item) => ({ class_name: item.class_name, label: item.label })),
          )
          return
        }
      } catch {
        /* fall through to the full knowledge base */
      }
      try {
        const all = await treatmentsApi.list()
        setDiseases(
          all
            .filter((item) => item.pathogen_type !== 'none')
            .map((item) => ({ class_name: item.class_name, label: `${item.crop} - ${item.disease}` })),
        )
      } catch {
        /* selector simply stays empty */
      }
    }
    loadDiseases()
  }, [])

  const fetchWeather = useCallback(async () => {
    if (!location && !coords) {
      toast.warning('Enter a place name or use your current location.')
      return
    }
    setLoading(true)
    setError(null)
    setRisk(null)
    try {
      const params = coords ? { lat: coords.latitude, lon: coords.longitude } : { location }
      setData(await weatherApi.current(params))
      if (location) localStorage.setItem(LOCATION_KEY, location)
    } catch (requestError) {
      setError(readableError(requestError))
      setData(null)
    } finally {
      setLoading(false)
    }
  }, [location, coords, toast])

  const fetchRisk = useCallback(async () => {
    if (!selectedClass) return
    setRiskLoading(true)
    try {
      const params = coords
        ? { class_name: selectedClass, lat: coords.latitude, lon: coords.longitude, severity_level: severity }
        : { class_name: selectedClass, location, severity_level: severity }
      const response = await weatherApi.risk(params)
      setRisk(response.risk)
    } catch (requestError) {
      toast.error(readableError(requestError))
    } finally {
      setRiskLoading(false)
    }
  }, [selectedClass, severity, location, coords, toast])

  // Re-score when the disease or severity changes, or a new forecast arrives - not on
  // every keystroke in the location box, which is why fetchRisk is left out.
  useEffect(() => {
    if (selectedClass && data) fetchRisk()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedClass, severity, data])

  const useMyLocation = useCallback(() => {
    if (!navigator.geolocation) {
      toast.warning('This browser cannot share your location.')
      return
    }
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setCoords({ latitude: position.coords.latitude, longitude: position.coords.longitude })
        setLocation('')
        toast.success('Location captured — press Search.')
      },
      () => toast.warning('Location permission denied.'),
      { timeout: 10000 },
    )
  }, [toast])

  if (configured === false) {
    return (
      <div className="mx-auto max-w-3xl px-4 py-10">
        <div className="card">
          <EmptyState
            icon={CloudOff}
            title="Weather features are not configured"
            description="The server needs a free OpenWeather API key before it can fetch forecasts and predict disease spread."
          />
          <div className="mx-6 mb-6 rounded-xl bg-slate-50 p-4 text-sm text-slate-600">
            <p className="font-semibold text-slate-800">To enable it:</p>
            <ol className="mt-2 list-decimal space-y-1 pl-5">
              <li>
                Get a free key at{' '}
                <a
                  href="https://openweathermap.org/api"
                  target="_blank"
                  rel="noreferrer"
                  className="font-medium text-leaf-700 underline"
                >
                  openweathermap.org/api
                </a>
              </li>
              <li>
                Add <code className="rounded bg-slate-200 px-1.5 py-0.5 text-xs">OPENWEATHER_API_KEY=your_key</code> to{' '}
                <code className="rounded bg-slate-200 px-1.5 py-0.5 text-xs">backend/.env</code>
              </li>
              <li>Restart the backend server</li>
            </ol>
          </div>
        </div>
      </div>
    )
  }

  if (configured === null) return <LoadingBlock className="py-24" />

  const current = data?.current

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <PageHero
        eyebrow="Weather intelligence"
        icon={CloudSun}
        title="Weather & disease spread risk"
        description="Check the forecast for your farm and see how favourable it is for a specific disease to spread."
      />

      {/* Location search */}
      <form
        onSubmit={(event) => {
          event.preventDefault()
          fetchWeather()
        }}
        className="card-padded mb-6 flex flex-wrap gap-3"
      >
        <div className="relative min-w-[14rem] flex-1">
          <MapPin className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="text"
            value={location}
            onChange={(event) => {
              setLocation(event.target.value)
              setCoords(null)
            }}
            placeholder="City,CountryCode — e.g. Ludhiana,IN"
            className="input pl-9"
            aria-label="Location"
          />
        </div>
        <button type="button" onClick={useMyLocation} className="btn-secondary" title="Use my location">
          <Crosshair className="h-4 w-4" />
          <span className="hidden sm:inline">My location</span>
        </button>
        <button type="submit" disabled={loading} className="btn-primary">
          {loading ? <Spinner className="h-4 w-4" /> : <Search className="h-4 w-4" />}
          Search
        </button>
      </form>

      {error && (
        <div className="mb-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm font-medium text-red-800">
          {error}
        </div>
      )}

      {!data && !loading && !error && (
        <div className="card">
          <EmptyState
            icon={CloudSun}
            title="Search for your location"
            description="Enter your city or use your device location to see the current weather and the 5-day forecast."
          />
        </div>
      )}

      {data && (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="space-y-6">
            {/* Current conditions */}
            <section className="card-padded">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                    Current conditions
                  </p>
                  <h2 className="mt-0.5 text-lg font-bold text-slate-900">{data.location.name}</h2>
                  <p className="mt-3 font-display text-4xl font-extrabold text-slate-900">
                    {Math.round(current.temperature_c)}°C
                  </p>
                  <p className="mt-0.5 text-sm capitalize text-slate-600">{current.description}</p>
                </div>
                {weatherIconUrl(current.icon) && (
                  <img src={weatherIconUrl(current.icon)} alt="" className="h-24 w-24" aria-hidden="true" />
                )}
              </div>

              <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-slate-100 pt-4 sm:grid-cols-4">
                <div className="rounded-xl bg-slate-50 p-2.5">
                  <dt className="flex items-center gap-1 text-xs text-slate-500">
                    <Droplets className="h-3.5 w-3.5" /> Humidity
                  </dt>
                  <dd className="mt-0.5 font-display font-bold text-slate-800">{current.humidity_pct}%</dd>
                </div>
                <div className="rounded-xl bg-slate-50 p-2.5">
                  <dt className="flex items-center gap-1 text-xs text-slate-500">
                    <Wind className="h-3.5 w-3.5" /> Wind
                  </dt>
                  <dd className="mt-0.5 font-display font-bold text-slate-800">{current.wind_speed_ms} m/s</dd>
                </div>
                <div className="rounded-xl bg-slate-50 p-2.5">
                  <dt className="flex items-center gap-1 text-xs text-slate-500">
                    <Thermometer className="h-3.5 w-3.5" /> Feels like
                  </dt>
                  <dd className="mt-0.5 font-display font-bold text-slate-800">
                    {Math.round(current.feels_like_c)}°C
                  </dd>
                </div>
                <div className="rounded-xl bg-slate-50 p-2.5">
                  <dt className="flex items-center gap-1 text-xs text-slate-500">
                    <CloudSun className="h-3.5 w-3.5" /> Rain (1 h)
                  </dt>
                  <dd className="mt-0.5 font-display font-bold text-slate-800">{current.rain_1h_mm || 0} mm</dd>
                </div>
              </dl>
            </section>

            {/* 5-day forecast */}
            <section className="card-padded">
              <h2 className="section-title">
                <CloudSun className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                5-day forecast
              </h2>
              <ul className="mt-4 divide-y divide-slate-100">
                {data.daily.map((day) => (
                  <li key={day.date} className="flex items-center gap-3 rounded-xl px-2 py-2.5 transition-colors hover:bg-slate-50">
                    <span className="w-20 shrink-0 text-sm font-medium text-slate-700">
                      {formatDate(day.date, { weekday: 'short', year: undefined })}
                    </span>
                    {weatherIconUrl(day.icon) && (
                      <img src={weatherIconUrl(day.icon)} alt="" className="h-9 w-9" aria-hidden="true" />
                    )}
                    <span className="min-w-0 flex-1 truncate text-sm text-slate-600">{day.condition}</span>
                    <span className="shrink-0 text-xs text-sky-600">{day.rain_total_mm} mm</span>
                    <span className="shrink-0 text-xs text-slate-500">{day.humidity_max_pct}%</span>
                    <span className="w-20 shrink-0 text-right text-sm font-semibold text-slate-800">
                      {Math.round(day.temp_min_c)}° / {Math.round(day.temp_max_c)}°
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          </div>

          {/* Risk assessment */}
          <div className="space-y-6">
            <section className="card-padded">
              <h2 className="section-title">Check spread risk for a disease</h2>
              <p className="mt-1 text-sm text-slate-600">
                Pick a disease to see whether this weather will help it spread.
              </p>

              <div className="mt-4 space-y-3">
                <div>
                  <label htmlFor="disease" className="label">
                    Disease
                  </label>
                  <select
                    id="disease"
                    value={selectedClass}
                    onChange={(event) => setSelectedClass(event.target.value)}
                    className="input"
                  >
                    <option value="">Select a disease...</option>
                    {diseases.map((item) => (
                      <option key={item.class_name} value={item.class_name}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label htmlFor="severity" className="label">
                    Current severity on your farm
                  </label>
                  <select
                    id="severity"
                    value={severity}
                    onChange={(event) => setSeverity(event.target.value)}
                    className="input"
                  >
                    {SEVERITY_LEVELS.map((level) => (
                      <option key={level} value={level}>
                        {level}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </section>

            {riskLoading && <LoadingBlock label="Scoring the forecast..." className="py-10" />}
            {!riskLoading && risk && <SpreadRiskPanel risk={risk} />}
          </div>
        </div>
      )}
    </div>
  )
}
