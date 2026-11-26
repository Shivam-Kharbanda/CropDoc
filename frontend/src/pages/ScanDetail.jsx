import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  Calendar,
  CloudSun,
  Download,
  MapPin,
  NotebookPen,
  Trash2,
} from 'lucide-react'
import { history as historyApi, treatments as treatmentsApi } from '../api/endpoints'
import { readableError } from '../api/client'
import ScanImage from '../components/ScanImage'
import TreatmentPlan from '../components/TreatmentPlan'
import FeedbackPanel from '../components/FeedbackPanel'
import { CircularGauge, ErrorBlock, LoadingBlock, Pill, SeverityBadge, Spinner, Toggle } from '../components/ui'
import { useToast } from '../context/ToastContext'
import { PATHOGEN_LABELS, PATHOGEN_STYLES, formatDateTime, riskStyle } from '../utils/format'
import { isOutsideLeafDomain, needsPredictionReview } from '../utils/prediction'

/** One saved scan: the stored photo, the diagnosis as recorded, and a fresh treatment plan. */
export default function ScanDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const toast = useToast()

  const [scan, setScan] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [plan, setPlan] = useState(null)
  const [preferOrganic, setPreferOrganic] = useState(false)
  const [busy, setBusy] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      setScan(await historyApi.get(id))
    } catch (requestError) {
      setError(readableError(requestError))
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    load()
  }, [load])

  // The stored record is compact, so the plan is rebuilt for the recorded severity.
  useEffect(() => {
    if (!scan) return undefined
    if (needsPredictionReview(scan)) {
      setPlan(null)
      return undefined
    }
    let cancelled = false
    treatmentsApi
      .recommendation(scan.class_name, scan.severity_level || 'Moderate', preferOrganic, scan.confidence)
      .then((data) => !cancelled && setPlan(data))
      .catch(() => !cancelled && setPlan(null))
    return () => {
      cancelled = true
    }
  }, [scan, preferOrganic])

  async function downloadReport() {
    setBusy('report')
    try {
      await historyApi.downloadReport(scan.id, preferOrganic)
    } catch (requestError) {
      toast.error(readableError(requestError))
    } finally {
      setBusy(null)
    }
  }

  async function remove() {
    if (!window.confirm('Delete this scan and its photo permanently? This cannot be undone.')) return
    setBusy('delete')
    try {
      await historyApi.remove(scan.id)
      toast.success('Scan deleted.')
      navigate('/history', { replace: true })
    } catch (requestError) {
      toast.error(readableError(requestError))
      setBusy(null)
    }
  }

  if (loading) return <LoadingBlock label="Loading scan..." className="py-24" />
  if (error) {
    return (
      <div className="mx-auto max-w-3xl p-6">
        <ErrorBlock message={error} onRetry={load} />
        <Link to="/history" className="btn-secondary mt-4">
          <ArrowLeft className="h-4 w-4" />
          Back to scan history
        </Link>
      </div>
    )
  }
  if (!scan) return null

  const confidencePct = scan.confidence * 100
  const outsideLeafDomain = isOutsideLeafDomain(scan)
  const needsReview = needsPredictionReview(scan)
  const risk = !needsReview && scan.spread_risk_level ? riskStyle(scan.spread_risk_level) : null
  const libraryLink = `/treatments/${encodeURIComponent(scan.class_name)}${
    scan.severity_level ? `?severity=${scan.severity_level}` : ''
  }`

  return (
    <div className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
      <Link to="/history" className="btn-ghost mb-4 -ml-2 no-print">
        <ArrowLeft className="h-4 w-4" />
        Scan history
      </Link>

      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="text-sm font-medium uppercase tracking-wide text-leaf-700">{scan.crop}</p>
          <h1 className="mt-1 font-display text-2xl font-extrabold tracking-tight text-slate-900 sm:text-3xl">
            {scan.disease}
          </h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-500">
            <span className="inline-flex items-center gap-1.5">
              <Calendar className="h-4 w-4" aria-hidden="true" />
              {formatDateTime(scan.created_at)}
            </span>
            {scan.location && (
              <span className="inline-flex items-center gap-1.5">
                <MapPin className="h-4 w-4" aria-hidden="true" />
                {scan.location}
              </span>
            )}
          </div>
        </div>

        <div className="flex flex-wrap gap-2 no-print">
          <button type="button" onClick={downloadReport} disabled={busy !== null} className="btn-secondary">
            {busy === 'report' ? <Spinner className="h-4 w-4" /> : <Download className="h-4 w-4" />}
            PDF report
          </button>
          <button
            type="button"
            onClick={remove}
            disabled={busy !== null}
            className="btn-secondary text-red-600 hover:border-red-300 hover:bg-red-50"
          >
            {busy === 'delete' ? <Spinner className="h-4 w-4" /> : <Trash2 className="h-4 w-4" />}
            Delete
          </button>
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="space-y-6">
          <div className="card overflow-hidden">
            <ScanImage
              scanId={scan.id}
              alt={`${scan.crop} leaf scanned on ${formatDateTime(scan.created_at)}`}
              className="max-h-[28rem] w-full bg-slate-900 object-contain"
              iconClassName="h-12 w-12"
            />
          </div>

          {scan.notes && (
            <section className="card-padded">
              <h2 className="section-title text-sm">
                <NotebookPen className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                Field note
              </h2>
              <p className="mt-2 whitespace-pre-line text-sm text-slate-700">{scan.notes}</p>
            </section>
          )}
        </div>

        <div className="space-y-6">
          <section className="card-padded">
            <div className="flex items-start justify-between gap-4">
              <div className="flex flex-wrap items-center gap-2">
                <Pill className={PATHOGEN_STYLES[scan.pathogen_type] || PATHOGEN_STYLES.unknown}>
                  {PATHOGEN_LABELS[scan.pathogen_type] || 'Unknown'}
                </Pill>
                {scan.severity_level && !needsReview && (
                  <SeverityBadge level={scan.severity_level} percentage={scan.severity_percentage} />
                )}
              </div>
              <CircularGauge value={confidencePct} size={72} strokeWidth={7} color={confidencePct >= 65 ? '#16a34a' : '#f97316'}>
                <span className="font-display text-lg font-extrabold leading-none text-slate-900">
                  {Math.round(confidencePct)}
                </span>
                <span className="text-[9px] font-bold uppercase leading-none text-slate-400">score</span>
              </CircularGauge>
            </div>

            <p className="mt-2 text-xs text-slate-500">
              Top-class model score, not a calibrated probability that the diagnosis is correct.
            </p>

            {!needsReview && (
              <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-slate-100 pt-4 text-sm">
                <div className="rounded-xl bg-slate-50 p-2.5">
                  <dt className="text-xs text-slate-500">Leaf area affected</dt>
                  <dd className="font-display font-semibold text-slate-800">
                    {scan.severity_percentage != null ? `${scan.severity_percentage.toFixed(1)}%` : '-'}
                  </dd>
                </div>
                <div className="rounded-xl bg-slate-50 p-2.5">
                  <dt className="text-xs text-slate-500">Lesion patches</dt>
                  <dd className="font-display font-semibold text-slate-800">{scan.lesion_count ?? '-'}</dd>
                </div>
              </dl>
            )}

            {outsideLeafDomain ? (
              <p role="alert" className="mt-4 flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-900">
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                This photo did not pass the leaf-image check; the predicted class may not be meaningful.
                Upload a clear photo of one supported crop leaf.
              </p>
            ) : scan.low_confidence ? (
              <p role="alert" className="mt-4 flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                This is an uncertain result. Retake a clear, close-up photo in daylight and confirm the
                diagnosis before choosing a treatment.
              </p>
            ) : null}

            {risk && (
              <div className="mt-4 flex items-center justify-between gap-3 rounded-xl bg-slate-50 p-3">
                <span className="flex items-center gap-2 text-sm text-slate-600">
                  <CloudSun className="h-4 w-4" aria-hidden="true" />
                  Weather spread risk at scan time
                </span>
                <span className={`badge ${risk.bg} ${risk.text}`}>
                  {scan.spread_risk_level}
                  {scan.spread_risk_score != null && ` · ${Math.round(scan.spread_risk_score)}/100`}
                </span>
              </div>
            )}

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
              <Link to={libraryLink} className="inline-flex items-center gap-1.5 text-sm font-semibold text-leaf-700 hover:underline">
                <BookOpen className="h-4 w-4" aria-hidden="true" />
                About this disease
              </Link>
              <span className="font-mono text-xs text-slate-400">{scan.class_name}</span>
            </div>
          </section>

          <FeedbackPanel
            key={scan.id}
            predictionId={scan.id}
            predictedClass={scan.class_name}
            initial={scan.feedback}
            canRevise
          />
        </div>
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 no-print">
        <p className="text-sm text-slate-600">
          {needsReview
            ? 'Review this model result before deciding on treatment.'
            : (
                <>
                  Treatment plan for a <strong>{(scan.severity_level || 'moderate').toLowerCase()}</strong> infection
                  {!scan.severity_level && ' (severity was not measured for this photo)'}.
                </>
              )}
        </p>
        {!needsReview && (
          <Toggle id="scan-organic" checked={preferOrganic} onChange={setPreferOrganic} label="Prefer organic" />
        )}
      </div>

      {needsReview ? (
        <p role="status" className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-950">
          Treatment guidance is withheld because this result needs review. Confirm the diagnosis
          before treating the crop.
        </p>
      ) : plan && (
        <div className="mt-4">
          <TreatmentPlan recommendation={plan} />
        </div>
      )}
    </div>
  )
}
