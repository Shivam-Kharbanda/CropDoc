import { AlertTriangle, CheckCircle2, Clock, Eye, ShieldAlert } from 'lucide-react'
import {
  PATHOGEN_LABELS,
  PATHOGEN_STYLES,
  confidenceColour,
  severityStyle,
} from '../utils/format'
import { isOutsideLeafDomain, needsPredictionReview } from '../utils/prediction'
import { CircularGauge, Pill } from './ui'

/** Ring colour that matches the same thresholds as the linear confidence bar. */
function gaugeHex(confidence) {
  if (confidence >= 0.85) return '#16a34a'
  if (confidence >= 0.65) return '#84cc16'
  if (confidence >= 0.5) return '#eab308'
  return '#f97316'
}

/** Show the model's best match without presenting its score as certainty. */
export default function DiagnosisCard({ result }) {
  const { confidence, is_healthy: isHealthy, severity } = result
  const colour = confidenceColour(confidence)
  const style = severityStyle(severity?.level)
  const alternatives = result.top_k?.slice(1) || []
  const outsideLeafDomain = isOutsideLeafDomain(result)
  const needsReview = needsPredictionReview(result)
  const warnings = result.warnings?.filter(
    (warning) =>
      !warning.startsWith('Low confidence (') &&
      !warning.startsWith('This image does not look like a plant leaf.'),
  )

  return (
    <section className="card overflow-hidden">
      <div className={`px-5 py-4 sm:px-6 ${isHealthy ? 'bg-leaf-50' : 'bg-slate-50'}`}>
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="mb-1 text-xs font-bold uppercase tracking-wide text-slate-500">
              {needsReview ? 'Possible match — review needed' : "Model's best match"}
            </p>
            <div className="flex items-center gap-2">
              {needsReview ? (
                <AlertTriangle className="h-6 w-6 shrink-0 text-amber-600" aria-hidden="true" />
              ) : isHealthy ? (
                <CheckCircle2 className="h-6 w-6 shrink-0 text-leaf-600" aria-hidden="true" />
              ) : (
                <ShieldAlert className="h-6 w-6 shrink-0 text-orange-500" aria-hidden="true" />
              )}
              <h2 className="truncate font-display text-xl font-bold text-slate-900 sm:text-2xl">
                {result.disease}
              </h2>
            </div>
            <p className="mt-1 text-sm text-slate-600">
              Crop: <span className="font-semibold text-slate-800">{result.crop}</span>
            </p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Pill className={PATHOGEN_STYLES[result.pathogen_type] || PATHOGEN_STYLES.unknown}>
                {PATHOGEN_LABELS[result.pathogen_type] || 'Unknown'}
              </Pill>
              {severity && !needsReview && (
                <span className={`badge ${style.bg} ${style.text}`}>
                  <span className={`h-2 w-2 rounded-full ${style.solid}`} aria-hidden="true" />
                  {severity.level}
                </span>
              )}
            </div>
          </div>

          {/* Confidence gauge */}
          <div className="flex shrink-0 items-center gap-3 self-start rounded-2xl bg-white/70 p-3 shadow-sm">
            <CircularGauge value={result.confidence_pct} size={72} strokeWidth={7} color={gaugeHex(confidence)}>
              <span className="font-display text-lg font-extrabold leading-none text-slate-900">
                {Math.round(result.confidence_pct || 0)}
              </span>
              <span className="text-[9px] font-bold uppercase leading-none text-slate-400">score</span>
            </CircularGauge>
            <div className="max-w-40">
              <p className={`text-xs font-bold uppercase tracking-wide ${colour.text}`}>Top-class model score</p>
              <p className="mt-1 text-[11px] leading-snug text-slate-600">
                Not the probability that this diagnosis is correct.
              </p>
            </div>
          </div>
        </div>
      </div>

      <div className="space-y-5 p-5 sm:p-6">
        {outsideLeafDomain ? (
          <p role="alert" className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-900">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              This photo did not pass the leaf-image check. The model still selects a match from its
              supported classes, but it may not be meaningful. Upload a clear photo of one supported crop leaf.
            </span>
          </p>
        ) : result.low_confidence ? (
          <p role="alert" className="flex items-start gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              <strong>Uncertain result.</strong> The top-class score is below the review threshold. Retake
              a clear, close-up photo in daylight and confirm the diagnosis before choosing a treatment.
            </span>
          </p>
        ) : null}

        {/* Alternatives the model considered */}
        {alternatives.length > 0 && (
          <div>
            <p className="mb-1 text-sm font-medium text-slate-700">Next-highest model scores</p>
            <p className="mb-2 text-xs text-slate-500">
              Scores are not calibrated probabilities of correctness.
            </p>
            <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {alternatives.map((candidate) => (
                <div key={candidate.class_name} className="rounded-xl bg-slate-50 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="min-w-0 truncate text-sm font-semibold text-slate-700">{candidate.label}</span>
                    <span className="shrink-0 text-xs font-bold tabular-nums text-slate-500">
                      {candidate.confidence_pct.toFixed(1)}%
                    </span>
                  </div>
                  <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-200">
                    <div
                      className="h-full rounded-full bg-slate-400"
                      style={{ width: `${Math.max(candidate.confidence_pct, 2)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Warnings from the backend (non-leaf image, severity failure, ...) */}
        {warnings?.length > 0 && (
          <ul className="space-y-1.5">
            {warnings.map((warning) => (
              <li
                key={warning}
                className="flex items-start gap-1.5 rounded-xl bg-slate-50 p-2.5 text-xs text-slate-700"
              >
                <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" aria-hidden="true" />
                {warning}
              </li>
            ))}
          </ul>
        )}

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-100 pt-3 text-xs text-slate-500">
          <span className="inline-flex items-center gap-1">
            <Clock className="h-3.5 w-3.5" /> {result.inference_ms?.toFixed(0)} ms
          </span>
          <span className="inline-flex items-center gap-1">
            <Eye className="h-3.5 w-3.5" /> Leaf likeness {(result.leaf_likeness * 100).toFixed(0)}%
          </span>
          {result.detections?.length > 0 && (
            <span>
              {result.detections.length} leaf region{result.detections.length === 1 ? '' : 's'} located
            </span>
          )}
          <span className="font-mono opacity-70">{result.class_name}</span>
        </div>
      </div>
    </section>
  )
}
