import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileDown,
  History as HistoryIcon,
  Search,
  ScanLine,
  Trash2,
} from 'lucide-react'
import { history as historyApi } from '../api/endpoints'
import { readableError } from '../api/client'
import { EmptyState, ErrorBlock, LoadingBlock, SeverityBadge } from '../components/ui'
import { PageHero } from '../components/Decor'
import ScanImage from '../components/ScanImage'
import { useToast } from '../context/ToastContext'
import { SEVERITY_LEVELS, formatDateTime, relativeTime } from '../utils/format'
import { needsPredictionReview } from '../utils/prediction'

const PAGE_SIZE = 12

export default function History() {
  const toast = useToast()
  const [page, setPage] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [skip, setSkip] = useState(0)
  const [severity, setSeverity] = useState('')
  const [search, setSearch] = useState('')
  const [debouncedSearch, setDebouncedSearch] = useState('')
  const [deleting, setDeleting] = useState(null)

  // Debounce the search box so typing does not fire a request per keystroke.
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search)
      setSkip(0)
    }, 350)
    return () => clearTimeout(timer)
  }, [search])

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setPage(
        await historyApi.list({
          skip,
          limit: PAGE_SIZE,
          severity: severity || undefined,
          search: debouncedSearch || undefined,
        }),
      )
    } catch (requestError) {
      setError(readableError(requestError))
    } finally {
      setLoading(false)
    }
  }, [skip, severity, debouncedSearch])

  useEffect(() => {
    load()
  }, [load])

  const remove = useCallback(
    async (id) => {
      if (!window.confirm('Delete this scan permanently? This cannot be undone.')) return
      setDeleting(id)
      try {
        await historyApi.remove(id)
        toast.success('Scan deleted.')
        // Deleting the only card on a later page would otherwise leave an empty page.
        if (page?.items.length === 1 && skip > 0) setSkip(Math.max(0, skip - PAGE_SIZE))
        else load()
      } catch (requestError) {
        toast.error(readableError(requestError))
      } finally {
        setDeleting(null)
      }
    },
    [load, toast, page, skip],
  )

  const download = useCallback(
    async (id) => {
      try {
        await historyApi.downloadReport(id)
        toast.success('Report downloaded.')
      } catch (requestError) {
        toast.error(readableError(requestError))
      }
    },
    [toast],
  )

  const exportCsv = useCallback(async () => {
    try {
      await historyApi.exportCsv()
      toast.success('History exported as CSV.')
    } catch (requestError) {
      toast.error(readableError(requestError))
    }
  }, [toast])

  const hasFilters = Boolean(severity || debouncedSearch)

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <PageHero
        eyebrow="Your records"
        icon={HistoryIcon}
        title="Scan history"
        description={page ? `${page.total} scan${page.total === 1 ? '' : 's'}` : 'Loading...'}
        visual={
          <button type="button" onClick={exportCsv} className="btn-secondary" disabled={!page?.total}>
            <FileDown className="h-4 w-4" />
            Export CSV
          </button>
        }
      />

      {/* Filters */}
      <div className="card-padded mb-6 flex flex-wrap gap-3">
        <div className="relative min-w-[14rem] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search by crop or disease..."
            className="input pl-9"
            aria-label="Search scans"
          />
        </div>
        <select
          value={severity}
          onChange={(event) => {
            setSeverity(event.target.value)
            setSkip(0)
          }}
          className="input w-auto min-w-[10rem]"
          aria-label="Filter by severity"
        >
          <option value="">All severities</option>
          {SEVERITY_LEVELS.map((level) => (
            <option key={level} value={level}>
              {level}
            </option>
          ))}
        </select>
        {hasFilters && (
          <button
            type="button"
            onClick={() => {
              setSeverity('')
              setSearch('')
              setSkip(0)
            }}
            className="btn-ghost"
          >
            Clear filters
          </button>
        )}
      </div>

      {error && <ErrorBlock message={error} onRetry={load} />}

      {loading && !page && <LoadingBlock label="Loading your scans..." />}

      {page && page.items.length === 0 && (
        <div className="card">
          <EmptyState
            icon={HistoryIcon}
            title={hasFilters ? 'No scans match those filters' : 'No scans yet'}
            description={
              hasFilters
                ? 'Try clearing the search or choosing a different severity.'
                : 'Analyse a leaf while signed in and it will be saved here automatically.'
            }
            action={
              !hasFilters && (
                <Link to="/detect" className="btn-primary mt-2">
                  <ScanLine className="h-4 w-4" />
                  Scan a leaf
                </Link>
              )
            }
          />
        </div>
      )}

      {page && page.items.length > 0 && (
        <>
          <div className={`grid gap-4 sm:grid-cols-2 lg:grid-cols-3 ${loading ? 'opacity-60' : ''}`}>
            {page.items.map((item) => (
              <article key={item.id} className="card card-hover flex flex-col overflow-hidden">
                <Link to={`/history/${item.id}`} className="block aspect-[4/3] w-full overflow-hidden bg-slate-100">
                  <ScanImage
                    scanId={item.id}
                    alt={`${item.crop} leaf scanned on ${formatDateTime(item.created_at)}`}
                    className="h-full w-full object-cover"
                    iconClassName="h-10 w-10"
                  />
                </Link>

                <div className="flex flex-1 flex-col p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h2 className="truncate text-sm font-bold text-slate-900">
                        <Link to={`/history/${item.id}`} className="hover:text-leaf-700">
                          {item.disease}
                        </Link>
                      </h2>
                      <p className="truncate text-xs text-slate-500">{item.crop}</p>
                    </div>
                    {item.severity_level && (
                      <SeverityBadge level={item.severity_level} percentage={item.severity_percentage} />
                    )}
                  </div>

                  <div className="mt-2.5 flex items-center gap-2 text-xs text-slate-500">
                    <span className="font-semibold text-slate-700">
                      {(item.confidence * 100).toFixed(0)}% model score
                    </span>
                    {needsPredictionReview(item) && (
                      <span className="badge bg-amber-100 text-amber-800">needs review</span>
                    )}
                  </div>

                  {item.notes && (
                    <p className="mt-2 truncate rounded bg-slate-50 px-2 py-1 text-xs text-slate-600">
                      {item.notes}
                    </p>
                  )}

                  <p className="mt-2 text-xs text-slate-400" title={formatDateTime(item.created_at)}>
                    {relativeTime(item.created_at)}
                    {item.location ? ` · ${item.location}` : ''}
                  </p>

                  <div className="mt-auto flex gap-2 pt-3">
                    <button
                      type="button"
                      onClick={() => download(item.id)}
                      className="btn-secondary flex-1 px-2 py-1.5 text-xs"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Report
                    </button>
                    <Link
                      to={`/history/${item.id}`}
                      className="btn-secondary flex-1 px-2 py-1.5 text-xs"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Details
                    </Link>
                    <button
                      type="button"
                      onClick={() => remove(item.id)}
                      disabled={deleting === item.id}
                      className="btn-ghost px-2 py-1.5 text-red-600 hover:bg-red-50"
                      aria-label="Delete scan"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </article>
            ))}
          </div>

          {/* Pagination */}
          {page.total > PAGE_SIZE && (
            <nav className="mt-8 flex items-center justify-center gap-3" aria-label="Pagination">
              <button
                type="button"
                onClick={() => setSkip(Math.max(0, skip - PAGE_SIZE))}
                disabled={skip === 0}
                className="btn-secondary"
              >
                <ChevronLeft className="h-4 w-4" />
                Previous
              </button>
              <span className="text-sm text-slate-600">
                {Math.floor(skip / PAGE_SIZE) + 1} of {Math.ceil(page.total / PAGE_SIZE)}
              </span>
              <button
                type="button"
                onClick={() => setSkip(skip + PAGE_SIZE)}
                disabled={!page.has_more}
                className="btn-secondary"
              >
                Next
                <ChevronRight className="h-4 w-4" />
              </button>
            </nav>
          )}
        </>
      )}
    </div>
  )
}
