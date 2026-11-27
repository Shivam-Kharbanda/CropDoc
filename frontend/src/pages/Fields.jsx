import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarClock, ChevronRight, LineChart, Plus, Sprout } from 'lucide-react'
import { plots as plotsApi, treatments as treatmentsApi } from '../api/endpoints'
import { readableError } from '../api/client'
import { useToast } from '../context/ToastContext'
import { EmptyState, ErrorBlock, LoadingBlock, SeverityBadge, Spinner } from '../components/ui'
import { TREND_STYLES, formatDate, relativeTime } from '../utils/format'

/** Fields the farmer tracks: repeat scans plus a spray log answer "is my spray working?". */
export default function Fields() {
  const toast = useToast()
  const [fields, setFields] = useState(null)
  const [limit, setLimit] = useState(50)
  const [error, setError] = useState(null)
  const [crops, setCrops] = useState([])
  const [form, setForm] = useState({ name: '', crop: '', notes: '' })
  const [saving, setSaving] = useState(false)
  const [showForm, setShowForm] = useState(false)

  const load = useCallback(() => {
    setError(null)
    plotsApi
      .list()
      .then((data) => {
        setFields(data.items)
        setLimit(data.limit)
        if (!data.items.length) setShowForm(true)
      })
      .catch((requestError) => setError(readableError(requestError)))
  }, [])

  useEffect(() => {
    load()
    treatmentsApi
      .crops()
      .then((data) => setCrops(data.crops.map((item) => item.crop)))
      .catch(() => setCrops([]))
  }, [load])

  const create = async (event) => {
    event.preventDefault()
    const name = form.name.trim()
    if (!name) {
      toast.warning('Give the field a name, e.g. "North block".')
      return
    }
    setSaving(true)
    try {
      const created = await plotsApi.create({ name, crop: form.crop || null, notes: form.notes.trim() || null })
      setFields((current) => [created, ...(current || [])])
      setForm({ name: '', crop: '', notes: '' })
      setShowForm(false)
      toast.success(`Field "${created.name}" created. Choose it on the Detect page when you scan.`)
    } catch (requestError) {
      toast.error(readableError(requestError))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6 lg:px-8">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900 sm:text-3xl">My fields</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-600">
            Scan the same field before and after spraying. CropDoc compares the damaged leaf area and tells you
            whether the treatment is working - or whether to switch products.
          </p>
        </div>
        {fields?.length > 0 && !showForm && fields.length < limit && (
          <button type="button" className="btn-primary" onClick={() => setShowForm(true)}>
            <Plus className="h-4 w-4" /> New field
          </button>
        )}
      </div>

      {showForm && (
        <form onSubmit={create} className="card-padded mb-6 grid gap-3 sm:grid-cols-[1fr_12rem] lg:grid-cols-[1fr_12rem_1fr_auto] lg:items-end">
          <div>
            <label htmlFor="field-name" className="label">Field name</label>
            <input id="field-name" className="input" maxLength={60} placeholder="e.g. North block, tomatoes"
              value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} autoFocus />
          </div>
          <div>
            <label htmlFor="field-crop" className="label">Crop <span className="font-normal text-slate-400">(optional)</span></label>
            <select id="field-crop" className="input" value={form.crop} onChange={(e) => setForm({ ...form, crop: e.target.value })}>
              <option value="">Any crop</option>
              {crops.map((crop) => <option key={crop} value={crop}>{crop}</option>)}
            </select>
          </div>
          <div className="sm:col-span-2 lg:col-span-1">
            <label htmlFor="field-notes" className="label">Notes <span className="font-normal text-slate-400">(optional)</span></label>
            <input id="field-notes" className="input" maxLength={500} placeholder="e.g. 2 acres near the tubewell"
              value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          </div>
          <div className="flex gap-2 sm:col-span-2 lg:col-span-1">
            <button type="submit" className="btn-primary" disabled={saving}>
              {saving ? <Spinner className="h-4 w-4" /> : <Plus className="h-4 w-4" />} Create
            </button>
            {fields?.length > 0 && (
              <button type="button" className="btn-secondary" onClick={() => setShowForm(false)}>Cancel</button>
            )}
          </div>
        </form>
      )}

      {error ? (
        <ErrorBlock message={error} onRetry={load} />
      ) : fields === null ? (
        <LoadingBlock label="Loading your fields..." />
      ) : fields.length === 0 ? (
        <div className="card">
          <EmptyState icon={Sprout} title="No fields yet"
            description="Create your first field above, then pick it on the Detect page each time you scan that field." />
        </div>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2">
          {fields.map((field) => (
            <li key={field.id}>
              <Link to={`/fields/${field.id}`} className="card-padded card-hover block h-full">
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h2 className="truncate font-display text-lg font-bold text-slate-900">{field.name}</h2>
                    <p className="text-xs text-slate-500">
                      {field.crop || 'Any crop'} · {field.scan_count} scan{field.scan_count === 1 ? '' : 's'} ·{' '}
                      {field.treatment_count} spray{field.treatment_count === 1 ? '' : 's'}
                    </p>
                  </div>
                  <ChevronRight className="h-5 w-5 shrink-0 text-slate-400" aria-hidden="true" />
                </div>
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <span className={`badge ${TREND_STYLES[field.status] || TREND_STYLES.no_data}`}>
                    <LineChart className="h-3.5 w-3.5" aria-hidden="true" /> {field.headline}
                  </span>
                  {field.latest_scan?.severity_level && (
                    <SeverityBadge level={field.latest_scan.severity_level} percentage={field.latest_scan.severity_percentage} />
                  )}
                </div>
                {field.latest_scan && (
                  <p className="mt-2 truncate text-xs text-slate-500">
                    Last scan {relativeTime(field.latest_scan.created_at)}: {field.latest_scan.label}
                  </p>
                )}
                {field.next_rescan_date && (
                  <p className="mt-1 flex items-center gap-1 text-xs font-medium text-amber-800">
                    <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" /> Rescan by {formatDate(field.next_rescan_date)}
                  </p>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
