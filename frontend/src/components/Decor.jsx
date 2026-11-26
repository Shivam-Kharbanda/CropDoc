/**
 * Shared decorative background pieces used to give each screen some visual
 * depth without any image assets - pure CSS/SVG so it never breaks or 404s.
 */
import { CloudSun, ShieldCheck } from 'lucide-react'
import { CircularGauge } from './ui'

/** Soft blurred colour blobs. Self-clipping, so it is safe inside any wrapper. */
export function GlowOrbs({ className = '' }) {
  return (
    <div className={`pointer-events-none absolute inset-0 overflow-hidden ${className}`} aria-hidden="true">
      <div className="absolute -left-20 -top-24 h-72 w-72 rounded-full bg-leaf-300/30 blur-3xl" />
      <div className="absolute -right-12 -top-20 h-64 w-64 rounded-full bg-sky-300/25 blur-3xl" />
      <div className="absolute -bottom-28 left-1/3 h-72 w-72 rounded-full bg-soil-300/20 blur-3xl" />
    </div>
  )
}

/** Faint dot-grid texture, fading out toward the edges. */
export function DotGrid({ className = '' }) {
  return (
    <div
      className={`bg-dot-grid pointer-events-none absolute inset-0 opacity-40 [mask-image:radial-gradient(ellipse_at_center,black,transparent_75%)] ${className}`}
      aria-hidden="true"
    />
  )
}

/**
 * Consistent decorative banner used at the top of most inner screens
 * (Dashboard, Weather, History, Treatments, ...). `visual` is an optional
 * node rendered to the right on large screens (e.g. a stat cluster); `children`
 * renders below the description (e.g. a search/filter bar).
 */
export function PageHero({ eyebrow, icon: Icon, title, description, actions, visual, children, className = '' }) {
  return (
    <div
      className={`relative mb-8 overflow-hidden rounded-3xl border border-slate-200/70 bg-white/70 p-6 shadow-sm backdrop-blur-sm sm:p-8 ${className}`}
    >
      <DotGrid />
      <GlowOrbs />
      <div className="relative grid gap-6 lg:grid-cols-[1fr_auto] lg:items-center lg:gap-10">
        <div>
          {eyebrow && (
            <span className="mb-3 inline-flex items-center gap-1.5 rounded-full bg-white px-3 py-1 text-xs font-bold uppercase tracking-wide text-leaf-700 shadow-sm ring-1 ring-leaf-100">
              {Icon && <Icon className="h-3.5 w-3.5" aria-hidden="true" />}
              {eyebrow}
            </span>
          )}
          <h1 className="font-display text-2xl font-extrabold tracking-tight text-slate-900 sm:text-3xl">
            {title}
          </h1>
          {description && <p className="mt-2 max-w-2xl text-sm text-slate-600 sm:text-base">{description}</p>}
          {actions && <div className="mt-5 flex flex-wrap items-center gap-3">{actions}</div>}
          {children && <div className="mt-5">{children}</div>}
        </div>
        {visual && <div className="relative shrink-0">{visual}</div>}
      </div>
    </div>
  )
}

/**
 * Illustrative "floating result" card used on the Detect hero. Clearly marked
 * as a sample so nobody mistakes it for a real, live diagnosis.
 */
export function ScanPreviewCard({ className = '' }) {
  return (
    <div className={`relative ${className}`} aria-hidden="true">
      <div
        className="absolute -bottom-4 -right-4 h-full w-full rounded-[1.75rem] bg-gradient-to-br from-soil-200/70 to-leaf-200/70 sm:-bottom-6 sm:-right-6"
      />
      <div className="relative w-72 animate-float rounded-[1.75rem] border border-slate-200 bg-white p-5 shadow-modal sm:w-80">
        <div className="flex items-center justify-between">
          <span className="badge bg-leaf-100 text-leaf-700">Sample scan</span>
          <span className="text-xs font-medium text-slate-400">Tomato leaf</span>
        </div>

        <div className="mt-4 flex items-center gap-4">
          <CircularGauge value={96} size={64} strokeWidth={6} color="#16a34a">
            <span className="font-display text-base font-extrabold leading-none text-slate-900">96</span>
            <span className="text-[8px] font-bold uppercase leading-none text-slate-400">score</span>
          </CircularGauge>
          <div className="min-w-0">
            <p className="truncate font-display text-base font-bold text-slate-900">Early blight</p>
            <p className="text-xs text-slate-500">Fungal · Mild severity</p>
          </div>
        </div>

        <div className="mt-4 space-y-1.5 border-t border-slate-100 pt-3">
          <div className="flex items-center justify-between text-xs">
            <span className="text-slate-500">Leaf area affected</span>
            <span className="font-semibold text-slate-700">8.2%</span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
            <div className="h-full w-[18%] rounded-full bg-yellow-500" />
          </div>
        </div>

        <div className="mt-3 flex items-center gap-1.5 rounded-xl bg-sky-50 px-2.5 py-2 text-xs font-medium text-sky-800">
          <CloudSun className="h-3.5 w-3.5 shrink-0" />
          Spread risk: low this week
        </div>
      </div>

      <div
        className="absolute -top-12 -left-8 hidden animate-float-delayed items-center gap-2 rounded-2xl border border-slate-200 bg-white px-3 py-2.5 shadow-elevated sm:flex"
        style={{ '--float-rotate': '-2deg' }}
      >
        <ShieldCheck className="h-4 w-4 shrink-0 text-leaf-600" />
        <span className="text-xs font-semibold text-slate-700">Treatment plan ready</span>
      </div>
    </div>
  )
}
