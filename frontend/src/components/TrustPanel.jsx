import { CircleHelp, ListChecks, ShieldCheck, ShieldQuestion } from 'lucide-react'

const VERDICTS = {
  confident: {
    icon: ShieldCheck,
    title: 'Statistically confident',
    chip: 'bg-leaf-100 text-leaf-800',
    bar: 'bg-leaf-500',
  },
  ambiguous: {
    icon: ListChecks,
    title: 'One of several possibilities',
    chip: 'bg-amber-100 text-amber-900',
    bar: 'bg-amber-500',
  },
  uncertain: {
    icon: ShieldQuestion,
    title: 'Lower certainty',
    chip: 'bg-amber-100 text-amber-900',
    bar: 'bg-amber-500',
  },
  unknown: {
    icon: ShieldQuestion,
    title: 'Not recognised',
    chip: 'bg-red-100 text-red-800',
    bar: 'bg-red-400',
  },
}

const SET_HEADINGS = {
  confident: () => 'Diagnosis',
  uncertain: () => 'Best guess',
  // Not a promise of coverage: the model has said the photo is outside what it knows.
  unknown: (count) => (count === 1 ? 'Closest match (not reliable)' : 'Closest matches (not reliable)'),
}

/**
 * The model's honest answer to "how sure are you?": a conformal prediction set
 * (the true disease is in this list with a known probability), plus an
 * out-of-distribution check for photos unlike anything it was trained on.
 */
export default function TrustPanel({ trust, feedbackAnchor = 'feedback' }) {
  if (!trust) return null
  const style = VERDICTS[trust.verdict] || VERDICTS.ambiguous
  const Icon = style.icon
  const coverage = Math.round((trust.coverage || 0) * 100)
  const members = trust.prediction_set || []
  const heading = SET_HEADINGS[trust.verdict]?.(members.length)
    ?? `The true disease is very likely one of these ${members.length}`

  return (
    <section className="card-padded" aria-labelledby="trust-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <h3 id="trust-title" className="section-title">
          <Icon className="h-4 w-4 text-leaf-600" aria-hidden="true" />
          How sure is the model?
        </h3>
        <span className={`badge ${style.chip}`}>{style.title}</span>
      </div>

      <p className="mt-2 text-sm text-slate-700">{trust.reason}</p>

      {members.length > 0 && (
        <div className="mt-4">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">{heading}</p>
          <ul className="space-y-2">
            {members.map((member, index) => (
              <li key={member.class_name} className="rounded-xl bg-slate-50 p-2.5">
                <div className="flex items-center justify-between gap-2 text-sm">
                  <span className="min-w-0 truncate font-semibold text-slate-800">
                    {member.label || member.class_name}
                    {index === 0 && members.length > 1 && (
                      <span className="ml-1.5 text-xs font-normal text-slate-500">(top match)</span>
                    )}
                  </span>
                  <span className="shrink-0 text-xs font-bold tabular-nums text-slate-500">
                    {(member.probability * 100).toFixed(1)}%
                  </span>
                </div>
                <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-200">
                  <div
                    className={`h-full rounded-full ${style.bar}`}
                    style={{ width: `${Math.max(member.probability * 100, 2)}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-4 rounded-xl border border-slate-200 bg-white p-3 text-xs leading-relaxed text-slate-600">
        {trust.verdict === 'unknown' ? (
          // The coverage guarantee only holds for photos like the calibration photos - this one is not.
          <p className="text-red-700">
            <strong>No guarantee for this photo.</strong> It is unlike the leaf photos the model was trained
            {trust.calibrated ? ' and calibrated' : ''} on, so the closest match is only a guess. The crop or
            disease may not be one the model knows.
          </p>
        ) : trust.calibrated ? (
          <p>
            <strong className="text-slate-800">{coverage}% guarantee.</strong> Calibrated with conformal
            prediction on {trust.num_calibration} held-out photos: for photos like those, the true disease is
            inside this list at least {coverage}% of the time. Real field photos can differ from the training
            photos, so always check the symptoms.
          </p>
        ) : (
          <p>
            <strong className="text-slate-800">Uncalibrated estimate.</strong> The list holds the top matches
            that make up {coverage}% of the model&apos;s score. Calibrate the model (see README) to turn this into a
            statistical guarantee.
          </p>
        )}
      </div>

      {trust.needs_review && (
        <a
          href={`#${feedbackAnchor}`}
          className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-leaf-700 hover:underline"
        >
          <CircleHelp className="h-4 w-4" aria-hidden="true" />
          Know the right answer? Tell the model below - uncertain cases teach it the most.
        </a>
      )}
    </section>
  )
}
