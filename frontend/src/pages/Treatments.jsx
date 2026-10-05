import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { BookOpen, ChevronRight, Search } from 'lucide-react'
import { treatments as treatmentsApi } from '../api/endpoints'
import { readableError } from '../api/client'
import { EmptyState, ErrorBlock, LoadingBlock, Pill } from '../components/ui'
import { PageHero } from '../components/Decor'
import { PATHOGEN_LABELS, PATHOGEN_STYLES } from '../utils/format'

const PATHOGEN_FILTERS = ['fungal', 'bacterial', 'viral', 'pest', 'none']

export default function Treatments() {
  const [entries, setEntries] = useState([])
  const [crops, setCrops] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [query, setQuery] = useState('')
  const [crop, setCrop] = useState('')
  const [pathogen, setPathogen] = useState('')
  // Class names matching the query on the server; null when no server search applies.
  const [hits, setHits] = useState(null)
  const [searching, setSearching] = useState(false)

  useEffect(() => {
    async function load() {
      setLoading(true)
      setError(null)
      try {
        const [list, cropList] = await Promise.all([treatmentsApi.list(), treatmentsApi.crops()])
        setEntries(list)
        setCrops(cropList.crops)
      } catch (requestError) {
        setError(readableError(requestError))
      } finally {
        setLoading(false)
      }
    }
    load()
  }, [])

  // Symptoms and scientific names are only searchable on the server (the list
  // endpoint returns summaries), so real queries go to /treatments/search.
  useEffect(() => {
    const needle = query.trim()
    if (needle.length < 2) {
      setHits(null)
      return undefined
    }
    let cancelled = false
    const timer = setTimeout(() => {
      setSearching(true)
      treatmentsApi
        .search(needle, 50)
        .then((list) => !cancelled && setHits(new Set(list.map((item) => item.class_name))))
        .catch(() => !cancelled && setHits(null))
        .finally(() => !cancelled && setSearching(false))
    }, 250)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [query])

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return entries.filter((entry) => {
      if (crop && entry.crop !== crop) return false
      if (pathogen && entry.pathogen_type !== pathogen) return false
      if (hits) return hits.has(entry.class_name)
      if (!needle) return true
      // One-letter queries (and a failed server search) fall back to a local match.
      return (
        entry.disease.toLowerCase().includes(needle) ||
        entry.crop.toLowerCase().includes(needle) ||
        entry.summary.toLowerCase().includes(needle)
      )
    })
  }, [entries, query, crop, pathogen, hits])

  if (loading) return <LoadingBlock label="Loading the disease library..." className="py-24" />
  if (error) {
    return (
      <div className="mx-auto max-w-3xl p-6">
        <ErrorBlock message={error} onRetry={() => window.location.reload()} />
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <PageHero
        eyebrow="Disease compendium"
        icon={BookOpen}
        title="Disease library"
        description={`${entries.length} diseases across ${crops.length} crops — symptoms, chemical and organic treatment, dosage and prevention.`}
      >
        <div className="flex flex-wrap gap-3">
          <div className="relative min-w-[14rem] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search a disease, crop or symptom..."
              className="input pl-9"
              aria-label="Search diseases"
            />
          </div>
          <select
            value={crop}
            onChange={(event) => setCrop(event.target.value)}
            className="input w-auto min-w-[11rem]"
            aria-label="Filter by crop"
          >
            <option value="">All crops</option>
            {crops.map((item) => (
              <option key={item.crop} value={item.crop}>
                {item.crop} ({item.diseases})
              </option>
            ))}
          </select>
        </div>

        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setPathogen('')}
            className={`badge border transition ${
              pathogen === '' ? 'border-leaf-300 bg-leaf-100 text-leaf-800' : 'border-slate-200 bg-white text-slate-600'
            }`}
          >
            All types
          </button>
          {PATHOGEN_FILTERS.map((type) => (
            <button
              key={type}
              type="button"
              onClick={() => setPathogen(pathogen === type ? '' : type)}
              className={`badge border transition ${
                pathogen === type
                  ? `border-transparent ${PATHOGEN_STYLES[type]}`
                  : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
              }`}
            >
              {PATHOGEN_LABELS[type]}
            </button>
          ))}
        </div>
      </PageHero>

      {filtered.length === 0 ? (
        <div className="card">
          <EmptyState
            icon={BookOpen}
            title="Nothing matches your search"
            description="Try a different disease name, crop or pathogen type."
          />
        </div>
      ) : (
        <>
          <p className="mb-3 text-sm text-slate-500">
            Showing {filtered.length} of {entries.length} diseases
            {searching && ' · searching...'}
          </p>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {filtered.map((entry) => (
              <Link
                key={entry.class_name}
                to={`/treatments/${encodeURIComponent(entry.class_name)}`}
                className="card card-hover group flex flex-col p-5"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="text-xs font-medium uppercase tracking-wide text-leaf-700">
                      {entry.crop}
                    </p>
                    <h2 className="mt-0.5 text-base font-bold text-slate-900">{entry.disease}</h2>
                  </div>
                  <Pill className={PATHOGEN_STYLES[entry.pathogen_type]}>
                    {PATHOGEN_LABELS[entry.pathogen_type]}
                  </Pill>
                </div>

                <p className="mt-2.5 line-clamp-3 flex-1 text-sm leading-relaxed text-slate-600">
                  {entry.summary}
                </p>

                <span className="mt-3 inline-flex items-center gap-1 text-sm font-semibold text-leaf-700">
                  View treatment
                  <ChevronRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                </span>
              </Link>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
