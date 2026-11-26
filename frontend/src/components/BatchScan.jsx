import { useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { AlertTriangle, ChevronDown, ExternalLink, Images, X } from 'lucide-react'
import DiagnosisCard from './DiagnosisCard'
import SeverityPanel from './SeverityPanel'
import SpreadRiskPanel from './SpreadRiskPanel'
import TreatmentPlan from './TreatmentPlan'
import FeedbackPanel from './FeedbackPanel'
import { SeverityBadge } from './ui'
import { fileSize } from '../utils/format'
import { needsPredictionReview } from '../utils/prediction'
import { BATCH_ACCEPTED_TYPES, MAX_BATCH_FILES, MAX_BATCH_FILE_MB } from '../hooks/useBatchFiles'

/** Multi-photo picker with numbered previews (state lives in hooks/useBatchFiles). */
export function BatchUploader({ items, problems, onAdd, onRemove, disabled = false }) {
  const inputRef = useRef(null)
  const [dragging, setDragging] = useState(false)
  const full = items.length >= MAX_BATCH_FILES

  const open = () => !disabled && !full && inputRef.current?.click()

  return (
    <div>
      <input
        ref={inputRef}
        type="file"
        accept={BATCH_ACCEPTED_TYPES.join(',')}
        multiple
        className="hidden"
        disabled={disabled}
        onChange={(event) => {
          onAdd(event.target.files)
          event.target.value = ''
        }}
      />

      <div
        role="button"
        tabIndex={disabled || full ? -1 : 0}
        onClick={open}
        onKeyDown={(event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault()
            open()
          }
        }}
        onDragOver={(event) => {
          event.preventDefault()
          if (!disabled && !full) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault()
          setDragging(false)
          if (!disabled && !full) onAdd(event.dataTransfer.files)
        }}
        className={`flex flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
          dragging ? 'border-leaf-500 bg-leaf-50' : 'border-slate-300 bg-slate-50 hover:border-leaf-400 hover:bg-leaf-50/50'
        } ${disabled || full ? 'cursor-not-allowed opacity-60' : 'cursor-pointer'}`}
      >
        <div className="rounded-full bg-white p-4 shadow-md">
          <Images className="h-7 w-7 text-leaf-600" aria-hidden="true" />
        </div>
        <div>
          <p className="font-display text-base font-bold text-slate-800">
            {full ? 'Batch is full' : `Drop up to ${MAX_BATCH_FILES} leaf photos, or click to choose`}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {items.length} / {MAX_BATCH_FILES} selected · JPEG, PNG or WebP · up to {MAX_BATCH_FILE_MB} MB each
          </p>
        </div>
      </div>

      {items.length > 0 && (
        <ul className="mt-4 grid grid-cols-3 gap-3 sm:grid-cols-4 lg:grid-cols-5">
          {items.map((item, index) => (
            <li key={item.id} className="relative overflow-hidden rounded-xl border border-slate-200 bg-white">
              <img src={item.url} alt={item.file.name} className="aspect-square w-full bg-slate-900 object-cover" />
              <span className="absolute left-1.5 top-1.5 rounded-full bg-black/60 px-1.5 text-[10px] font-bold text-white">
                {index + 1}
              </span>
              <button
                type="button"
                onClick={() => onRemove(item.id)}
                disabled={disabled}
                className="absolute right-1.5 top-1.5 rounded-full bg-white/90 p-1 text-slate-700 shadow hover:bg-white disabled:opacity-50"
                aria-label={`Remove ${item.file.name}`}
              >
                <X className="h-3.5 w-3.5" />
              </button>
              <p className="truncate px-2 py-1 text-[11px] text-slate-600" title={item.file.name}>
                {fileSize(item.file.size)}
              </p>
            </li>
          ))}
        </ul>
      )}

      {problems.length > 0 && (
        <ul className="mt-3 space-y-1">
          {problems.map((problem) => (
            <li key={problem} className="flex items-start gap-1.5 text-xs font-medium text-red-600">
              <X className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {problem}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/**
 * One row per submitted photo. `run.items` is the selection as it was sent, and
 * the server keeps successful results in upload order while each failure carries
 * its `index` - which is how rows are matched back to photos.
 */
export function BatchResults({ run }) {
  const [openIndex, setOpenIndex] = useState(null)
  const { items, data } = run

  const rows = useMemo(() => {
    const failures = new Map((data.errors || []).map((entry) => [entry.index, entry.error]))
    let next = 0
    return items.map((item, index) =>
      failures.has(index) ? { item, error: failures.get(index) } : { item, result: data.results[next++] },
    )
  }, [items, data])

  const healthy = data.results.filter((result) => result.is_healthy).length
  const saved = data.results.some((result) => result.saved)

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="badge bg-slate-100 text-slate-700">{data.total} photos</span>
        <span className="badge bg-leaf-100 text-leaf-800">{healthy} healthy</span>
        <span className="badge bg-orange-100 text-orange-800">{data.succeeded - healthy} diseased</span>
        {data.failed > 0 && <span className="badge bg-red-100 text-red-800">{data.failed} could not be read</span>}
        <span className="text-xs text-slate-500">
          {saved ? 'Saved to your scan history.' : 'Sign in to keep these results in your history.'}
        </span>
      </div>

      <ul className="space-y-3">
        {rows.map(({ item, result, error }, index) => {
          const isOpen = openIndex === index
          return (
            <li key={item.id} className="card overflow-hidden">
              <div className="flex items-center gap-3 p-3">
                <img src={item.url} alt="" className="h-14 w-14 shrink-0 rounded-xl bg-slate-100 object-cover" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-xs text-slate-500">
                    {index + 1}. {item.file.name}
                  </p>
                  {result ? (
                    <p className="truncate text-sm font-semibold text-slate-900">
                      {result.disease} <span className="font-normal text-slate-500">· {result.crop}</span>
                    </p>
                  ) : (
                    <p className="flex items-center gap-1.5 text-sm font-medium text-red-700">
                      <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                      {error}
                    </p>
                  )}
                </div>
                {result && (
                  <>
                    {needsPredictionReview(result) && (
                      <span className="hidden badge bg-amber-100 text-amber-800 sm:inline-flex">needs review</span>
                    )}
                    <span
                      title="Top-class model score; not a calibrated probability of correctness"
                      className="hidden text-xs font-bold tabular-nums text-slate-600 sm:inline"
                    >
                      {Math.round(result.confidence_pct)}%
                    </span>
                    {result.severity && (
                      <SeverityBadge level={result.severity.level} percentage={result.severity.percentage} />
                    )}
                    <button
                      type="button"
                      onClick={() => setOpenIndex(isOpen ? null : index)}
                      className="btn-ghost px-2"
                      aria-expanded={isOpen}
                      aria-label={isOpen ? 'Hide details' : 'Show details'}
                    >
                      <ChevronDown className={`h-4 w-4 transition-transform ${isOpen ? 'rotate-180' : ''}`} />
                    </button>
                  </>
                )}
              </div>

              {result && isOpen && (
                <div className="space-y-6 border-t border-slate-100 bg-slate-50/60 p-4">
                  <DiagnosisCard result={result} />
                  <div className={result.spread_risk ? 'grid gap-6 lg:grid-cols-2' : ''}>
                    {!needsPredictionReview(result) && <SeverityPanel severity={result.severity} />}
                    {result.spread_risk && !needsPredictionReview(result) && (
                      <SpreadRiskPanel risk={result.spread_risk} />
                    )}
                  </div>
                  {needsPredictionReview(result) ? (
                    <p role="status" className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
                      Treatment guidance is withheld until this result is reviewed. Retake the photo
                      or confirm the diagnosis before treating the crop.
                    </p>
                  ) : (
                    <TreatmentPlan recommendation={result.recommendation} />
                  )}
                  <FeedbackPanel
                    key={result.id}
                    predictionId={result.id}
                    predictedClass={result.class_name}
                    canRevise={result.saved}
                  />
                  {result.saved && (
                    <Link to={`/history/${result.id}`} className="btn-secondary">
                      <ExternalLink className="h-4 w-4" />
                      Open in scan history
                    </Link>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
