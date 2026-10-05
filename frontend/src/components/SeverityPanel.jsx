import { Activity } from 'lucide-react'
import { SEVERITY_LEVELS, severityStyle } from '../utils/format'

/** Visualises the OpenCV lesion-area severity estimate. */
export default function SeverityPanel({ severity }) {
  if (!severity) return null

  const style = severityStyle(severity.level)
  const currentIndex = SEVERITY_LEVELS.indexOf(severity.level)
  const bandWidth = 100 / SEVERITY_LEVELS.length
  const hasBandRange = Number.isFinite(severity.band_min_pct) && Number.isFinite(severity.band_max_pct)

  return (
    <section className="card-padded">
      <h3 className="section-title">
        <Activity className="h-4 w-4 text-leaf-600" aria-hidden="true" />
        Disease severity
      </h3>

      <div className="mt-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className={`font-display text-4xl font-extrabold ${style.text}`}>
            {severity.percentage.toFixed(1)}
            <span className="text-2xl">%</span>
          </p>
          <p className="mt-0.5 text-xs text-slate-500">
            of leaf area affected
            {hasBandRange &&
              ` · ${severity.level} band is ${Math.round(severity.band_min_pct)}-${Math.round(severity.band_max_pct)}%`}
          </p>
        </div>
        <span className={`badge ${style.bg} ${style.text} text-sm`}>{severity.level}</span>
      </div>

      {/* Band scale with a marker over the current stage */}
      <div className="relative mt-7">
        <div
          className="absolute -top-3 -translate-x-1/2 transition-all duration-500"
          style={{ left: `${(currentIndex + 0.5) * bandWidth}%` }}
        >
          <span
            className="block h-0 w-0 border-x-8 border-t-8 border-x-transparent"
            style={{ borderTopColor: style.hex }}
            aria-hidden="true"
          />
        </div>
        <div className="flex h-3 gap-1 overflow-hidden rounded-full">
          {SEVERITY_LEVELS.map((level, index) => {
            const bandStyle = severityStyle(level)
            return (
              <div
                key={level}
                className={`flex-1 rounded-full transition-opacity ${bandStyle.solid} ${
                  index <= currentIndex ? 'opacity-100' : 'opacity-20'
                }`}
              />
            )
          })}
        </div>
        <div className="mt-1.5 flex justify-between text-[10px] font-medium uppercase tracking-wide text-slate-400">
          {SEVERITY_LEVELS.map((level) => (
            <span key={level} className={level === severity.level ? style.text : ''}>
              {level}
            </span>
          ))}
        </div>
      </div>

      <p className={`mt-4 rounded-xl p-3 text-sm ${style.bg} ${style.text}`}>{severity.advice}</p>

      <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-slate-100 pt-4 text-sm sm:grid-cols-3">
        <div className="rounded-xl bg-slate-50 p-2.5">
          <dt className="text-xs text-slate-500">Lesion patches</dt>
          <dd className="font-display font-semibold text-slate-800">{severity.lesion_count}</dd>
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <dt className="text-xs text-slate-500">Largest lesion</dt>
          <dd className="font-display font-semibold text-slate-800">
            {(severity.largest_lesion_ratio * 100).toFixed(1)}%
          </dd>
        </div>
        <div className="rounded-xl bg-slate-50 p-2.5">
          <dt className="text-xs text-slate-500">Estimate confidence</dt>
          <dd className="font-display font-semibold text-slate-800">{(severity.confidence * 100).toFixed(0)}%</dd>
        </div>
      </dl>

      <p className="mt-3 text-[11px] leading-relaxed text-slate-400">
        Severity is measured with classical image processing: the leaf is segmented from the
        background, then symptomatic tissue is detected relative to the leaf&apos;s own healthy
        colour, so the reading does not shift with lighting.
      </p>
    </section>
  )
}
