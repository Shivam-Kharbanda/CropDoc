/** Formatting and colour helpers shared across screens. */

export const SEVERITY_LEVELS = ['Healthy', 'Mild', 'Moderate', 'Severe']

export const SEVERITY_STYLES = {
  Healthy: {
    text: 'text-leaf-700',
    bg: 'bg-leaf-100',
    border: 'border-leaf-300',
    solid: 'bg-leaf-600',
    hex: '#16a34a',
    ring: 'ring-leaf-500',
  },
  Mild: {
    text: 'text-yellow-800',
    bg: 'bg-yellow-100',
    border: 'border-yellow-300',
    solid: 'bg-yellow-500',
    hex: '#eab308',
    ring: 'ring-yellow-500',
  },
  Moderate: {
    text: 'text-orange-800',
    bg: 'bg-orange-100',
    border: 'border-orange-300',
    solid: 'bg-orange-500',
    hex: '#f97316',
    ring: 'ring-orange-500',
  },
  Severe: {
    text: 'text-red-800',
    bg: 'bg-red-100',
    border: 'border-red-300',
    solid: 'bg-red-600',
    hex: '#dc2626',
    ring: 'ring-red-500',
  },
}

export const RISK_STYLES = {
  Low: { text: 'text-leaf-700', bg: 'bg-leaf-100', hex: '#16a34a' },
  Moderate: { text: 'text-yellow-800', bg: 'bg-yellow-100', hex: '#eab308' },
  High: { text: 'text-orange-800', bg: 'bg-orange-100', hex: '#f97316' },
  'Very High': { text: 'text-red-800', bg: 'bg-red-100', hex: '#dc2626' },
}

/** Badge colours for a field's treatment-trend status. */
export const TREND_STYLES = {
  recovered: 'bg-leaf-100 text-leaf-800',
  improving: 'bg-leaf-100 text-leaf-800',
  stable: 'bg-sky-100 text-sky-800',
  worsening: 'bg-red-100 text-red-800',
  too_early: 'bg-slate-100 text-slate-700',
  awaiting_rescan: 'bg-amber-100 text-amber-900',
  single_scan: 'bg-slate-100 text-slate-700',
  no_data: 'bg-slate-100 text-slate-600',
}

export const PATHOGEN_LABELS = {
  fungal: 'Fungal',
  bacterial: 'Bacterial',
  viral: 'Viral',
  pest: 'Pest',
  none: 'Healthy',
  unknown: 'Unknown',
}

export const PATHOGEN_STYLES = {
  fungal: 'bg-purple-100 text-purple-800',
  bacterial: 'bg-sky-100 text-sky-800',
  viral: 'bg-rose-100 text-rose-800',
  pest: 'bg-amber-100 text-amber-800',
  none: 'bg-leaf-100 text-leaf-800',
  unknown: 'bg-slate-100 text-slate-700',
}

export function severityStyle(level) {
  return SEVERITY_STYLES[level] || SEVERITY_STYLES.Moderate
}

export function riskStyle(level) {
  return RISK_STYLES[level] || RISK_STYLES.Moderate
}

/** 0.8734 -> "87.3%" */
export function percent(value, digits = 1) {
  if (value == null || Number.isNaN(value)) return '-'
  return `${(value * 100).toFixed(digits)}%`
}

export function number(value, digits = 1) {
  if (value == null || Number.isNaN(value)) return '-'
  return Number(value).toFixed(digits)
}

/** Colour the model's top-class score without implying that it is calibrated certainty. */
export function confidenceColour(confidence) {
  if (confidence >= 0.85) return { bar: 'bg-leaf-500', text: 'text-leaf-700' }
  if (confidence >= 0.65) return { bar: 'bg-lime-500', text: 'text-lime-700' }
  if (confidence >= 0.5) return { bar: 'bg-yellow-500', text: 'text-yellow-700' }
  return { bar: 'bg-orange-500', text: 'text-orange-700' }
}

/** A bare 'YYYY-MM-DD' is a calendar day; `new Date()` would read it as UTC midnight. */
export function parseDay(value) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value || '')
  return match ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3])) : new Date(value)
}

export function formatDate(value, options = {}) {
  if (!value) return '-'
  const date = parseDay(value)
  if (Number.isNaN(date.getTime())) return '-'
  return date.toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    ...options,
  })
}

export function formatDateTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '-'
  return date.toLocaleString(undefined, {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

export function relativeTime(value) {
  if (!value) return '-'
  const date = new Date(value)
  const seconds = Math.floor((Date.now() - date.getTime()) / 1000)
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h ago`
  if (seconds < 604800) return `${Math.floor(seconds / 86400)} d ago`
  return formatDate(value)
}

/** "Tomato___Late_blight" -> "Tomato - Late Blight" (fallback when no label). */
export function prettyClassName(className) {
  if (!className) return '-'
  const [crop, disease] = className.includes('___') ? className.split('___') : ['', className]
  const title = (text) =>
    text
      .replace(/_/g, ' ')
      .replace(/\s+/g, ' ')
      .trim()
      .replace(/\b\w/g, (character) => character.toUpperCase())
  return crop ? `${title(crop)} - ${title(disease)}` : title(disease)
}

export function fileSize(bytes) {
  if (!bytes) return '0 B'
  const units = ['B', 'KB', 'MB', 'GB']
  const index = Math.floor(Math.log(bytes) / Math.log(1024))
  return `${(bytes / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`
}

/** Weather icon code -> OpenWeather asset URL. */
export function weatherIconUrl(icon) {
  return icon ? `https://openweathermap.org/img/wn/${icon}@2x.png` : null
}
