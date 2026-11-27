import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BrainCircuit, ChevronRight } from 'lucide-react'
import { learning as learningApi } from '../api/endpoints'
import { relativeTime } from '../utils/format'

/**
 * Active learning, made visible: the scans the model is least sure about are
 * the ones whose confirmation teaches it the most.
 */
export default function LearningCard({ className = '' }) {
  const [queue, setQueue] = useState(null)
  const [summary, setSummary] = useState(null)

  useEffect(() => {
    learningApi.reviewQueue(3).then(setQueue).catch(() => setQueue(null))
    learningApi.summary().then(setSummary).catch(() => setSummary(null))
  }, [])

  if (!queue && !summary) return null

  return (
    <section className={`card-padded ${className}`}>
      <h2 className="section-title">
        <BrainCircuit className="h-4 w-4 text-leaf-600" aria-hidden="true" />
        Help the model learn
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        These are your scans the model was least sure about. Telling it the right answer improves the next
        version for every farmer.
      </p>

      {queue?.items?.length > 0 ? (
        <ul className="mt-3 divide-y divide-slate-100">
          {queue.items.map((item) => (
            <li key={item.id}>
              <Link to={`/history/${item.id}#feedback`} className="flex items-center justify-between gap-2 py-2.5 hover:bg-slate-50">
                <span className="min-w-0">
                  <span className="block truncate text-sm font-semibold text-slate-800">{item.label}</span>
                  <span className="text-xs text-slate-500">
                    {relativeTime(item.created_at)}
                    {item.trust_verdict === 'ambiguous' && ' · model unsure between options'}
                    {item.trust_verdict === 'uncertain' && ' · lower certainty'}
                    {item.trust_verdict === 'unknown' && ' · not recognised'}
                  </span>
                </span>
                <span className="flex shrink-0 items-center gap-1 text-xs font-semibold text-leaf-700">
                  Confirm <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        queue && <p className="mt-3 rounded-xl bg-leaf-50 p-3 text-sm text-leaf-900">Nothing to review - thank you!</p>
      )}
      {queue?.total > (queue?.items?.length || 0) && (
        <p className="mt-1 text-xs text-slate-500">{queue.total - queue.items.length} more waiting.</p>
      )}

      {summary && (
        <>
          <p className="mt-4 border-t border-slate-100 pt-3 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Across all farmers
          </p>
          <dl className="mt-2 grid grid-cols-3 gap-2 text-center">
            <div>
              <dt className="text-xs text-slate-500">Labelled by farmers</dt>
              <dd className="font-display text-lg font-bold text-slate-900">{summary.labelled_examples}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Corrections</dt>
              <dd className="font-display text-lg font-bold text-slate-900">{summary.corrected}</dd>
            </div>
            <div>
              <dt className="text-xs text-slate-500">Flagged uncertain</dt>
              <dd className="font-display text-lg font-bold text-slate-900">{summary.scans_flagged_for_review}</dd>
            </div>
          </dl>
        </>
      )}
      {summary?.top_confusions?.length > 0 && (
        <p className="mt-2 text-xs text-slate-500">
          Most common field mistake: {summary.top_confusions[0].predicted} → {summary.top_confusions[0].actual} (
          {summary.top_confusions[0].count}×)
        </p>
      )}
    </section>
  )
}
