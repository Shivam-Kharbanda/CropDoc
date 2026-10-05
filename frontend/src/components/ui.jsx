import { Loader2 } from 'lucide-react'
import { severityStyle } from '../utils/format'

/** Small shared primitives used across every screen. */

export function Spinner({ className = 'h-5 w-5' }) {
  return <Loader2 className={`animate-spin ${className}`} aria-hidden="true" />
}

export function LoadingBlock({ label = 'Loading...', className = 'py-16' }) {
  return (
    <div className={`flex flex-col items-center justify-center gap-3 text-slate-500 ${className}`}>
      <Spinner className="h-7 w-7 text-leaf-600" />
      <p className="text-sm font-medium">{label}</p>
    </div>
  )
}

export function EmptyState({ icon: Icon, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-14 text-center">
      {Icon && (
        <div className="rounded-full bg-slate-100 p-4">
          <Icon className="h-7 w-7 text-slate-400" aria-hidden="true" />
        </div>
      )}
      <h3 className="font-display text-base font-semibold text-slate-800">{title}</h3>
      {description && <p className="max-w-sm text-sm text-slate-500">{description}</p>}
      {action}
    </div>
  )
}

export function ErrorBlock({ message, onRetry }) {
  return (
    <div className="rounded-2xl border border-red-200 bg-red-50 p-5 text-center">
      <p className="text-sm font-medium text-red-800">{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary mt-3">
          Try again
        </button>
      )}
    </div>
  )
}

export function SeverityBadge({ level, percentage, className = '' }) {
  const style = severityStyle(level)
  return (
    <span className={`badge ${style.bg} ${style.text} ${className}`}>
      <span className={`h-2 w-2 rounded-full ${style.solid}`} aria-hidden="true" />
      {level}
      {percentage != null && <span className="opacity-75">· {Number(percentage).toFixed(1)}%</span>}
    </span>
  )
}

export function Skeleton({ className = 'h-4 w-full' }) {
  return <div className={`skeleton ${className}`} />
}

/** Small inline trend line - draws straight from raw numbers, no chart library needed. */
export function Sparkline({ data = [], color = '#15803d', height = 28 }) {
  const clean = (data || []).filter((value) => Number.isFinite(value))
  if (clean.length < 2) return null

  const max = Math.max(...clean)
  const min = Math.min(...clean)
  const range = max - min || 1
  const step = 100 / (clean.length - 1)
  const points = clean.map((value, index) => `${index * step},${100 - ((value - min) / range) * 100}`)
  const linePath = `M${points.join(' L')}`
  const areaPath = `${linePath} L100,100 L0,100 Z`

  return (
    <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="w-full overflow-visible" style={{ height }}>
      <path d={areaPath} fill={color} fillOpacity="0.12" stroke="none" />
      <path
        d={linePath}
        fill="none"
        stroke={color}
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  )
}

/** Full circular progress ring, e.g. model confidence. Put the readout in `children`. */
export function CircularGauge({ value = 0, size = 96, strokeWidth = 9, color = '#15803d', trackColor = '#e2e8f0', children }) {
  const clamped = Math.max(0, Math.min(100, value))
  const radius = (size - strokeWidth) / 2
  const circumference = 2 * Math.PI * radius
  const offset = circumference * (1 - clamped / 100)

  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke={trackColor} strokeWidth={strokeWidth} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          className="transition-[stroke-dashoffset] duration-700 ease-out"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">{children}</div>
    </div>
  )
}

/** Half-circle "speedometer" gauge, e.g. a 0-100 risk score. Put the readout in `children`. */
export function SemiGauge({ value = 0, size = 176, strokeWidth = 14, color = '#f97316', trackColor = '#e2e8f0', children }) {
  const clamped = Math.max(0, Math.min(100, value))
  const height = size / 2 + strokeWidth / 2 + 4
  const radius = (size - strokeWidth) / 2
  const cy = size / 2
  const circumference = Math.PI * radius
  const offset = circumference * (1 - clamped / 100)
  const path = `M ${strokeWidth / 2} ${cy} A ${radius} ${radius} 0 0 1 ${size - strokeWidth / 2} ${cy}`

  return (
    <div className="relative" style={{ width: size, height }}>
      <svg width={size} height={height} viewBox={`0 0 ${size} ${height}`}>
        <path d={path} fill="none" stroke={trackColor} strokeWidth={strokeWidth} strokeLinecap="round" />
        <path
          d={path}
          fill="none"
          stroke={color}
          strokeWidth={strokeWidth}
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          strokeLinecap="round"
          className="transition-[stroke-dashoffset] duration-700 ease-out"
        />
      </svg>
      <div className="absolute inset-x-0 bottom-0 flex flex-col items-center justify-center text-center">{children}</div>
    </div>
  )
}

/** Pill-shaped segmented tab/switch control. Renders buttons only - you own the content. */
export function Tabs({ tabs, active, onChange, className = '' }) {
  return (
    <div className={`segmented w-full overflow-x-auto sm:w-auto ${className}`} role="tablist">
      {tabs.map((tab) => (
        <button
          key={tab.value}
          type="button"
          role="tab"
          aria-selected={active === tab.value}
          onClick={() => onChange(tab.value)}
          className={`whitespace-nowrap ${active === tab.value ? 'segmented-btn-active' : 'segmented-btn'}`}
        >
          {tab.label}
        </button>
      ))}
    </div>
  )
}

const STAT_ACCENTS = {
  leaf: { chip: 'bg-leaf-100 text-leaf-700', spark: '#15803d' },
  amber: { chip: 'bg-amber-100 text-amber-700', spark: '#d97706' },
  red: { chip: 'bg-red-100 text-red-700', spark: '#dc2626' },
  sky: { chip: 'bg-sky-100 text-sky-700', spark: '#0284c7' },
  slate: { chip: 'bg-slate-100 text-slate-600', spark: '#64748b' },
}

export function StatCard({ icon: Icon, label, value, hint, accent = 'leaf', spark }) {
  const style = STAT_ACCENTS[accent] || STAT_ACCENTS.leaf
  return (
    <div className="card-padded">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
          <p className="mt-1.5 font-display text-2xl font-bold text-slate-900">{value}</p>
          {hint && <p className="mt-1 truncate text-xs text-slate-500">{hint}</p>}
        </div>
        {Icon && (
          <div className={`icon-chip ${style.chip}`}>
            <Icon className="h-5 w-5" aria-hidden="true" />
          </div>
        )}
      </div>
      {spark?.length > 1 && (
        <div className="mt-3 border-t border-slate-100 pt-2.5">
          <Sparkline data={spark} color={style.spark} />
        </div>
      )}
    </div>
  )
}

export function Toggle({ checked, onChange, label, description, id }) {
  return (
    <label htmlFor={id} className="flex cursor-pointer items-start gap-3">
      <button
        type="button"
        id={id}
        role="switch"
        aria-checked={checked}
        onClick={() => onChange(!checked)}
        className={`relative mt-0.5 h-6 w-11 shrink-0 rounded-full transition-colors ${
          checked ? 'bg-leaf-600' : 'bg-slate-300'
        }`}
      >
        <span
          className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-transform ${
            checked ? 'translate-x-[22px]' : 'translate-x-0.5'
          }`}
        />
      </button>
      <span className="min-w-0">
        <span className="block text-sm font-medium text-slate-800">{label}</span>
        {description && <span className="block text-xs text-slate-500">{description}</span>}
      </span>
    </label>
  )
}

export function Pill({ children, className = 'bg-slate-100 text-slate-700' }) {
  return <span className={`badge ${className}`}>{children}</span>
}
