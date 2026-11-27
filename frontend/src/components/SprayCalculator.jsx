import { useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, Calculator, CalendarClock, CalendarPlus, CheckCircle2, Droplets, IndianRupee, Ban } from 'lucide-react'
import { spray as sprayApi } from '../api/endpoints'
import { readableError } from '../api/client'
import { Spinner } from './ui'
import { formatDate } from '../utils/format'
import { addDays, downloadCalendar } from '../utils/calendar'

const STORAGE_KEY = 'cropdoc.spray'
// Same rescan interval as treatment tracking (backend/app/services/tracking.py).
const RESCAN_AFTER_DAYS = 7
const UNITS = [
  { value: 'acre', label: 'acre / killa' },
  { value: 'hectare', label: 'hectare' },
  { value: 'kanal', label: 'kanal' },
]
const DEFAULTS = { area: '1', unit: 'acre', tank: '15', water: '200', cropValue: '', appCost: '', harvest: '', prices: {} }

const VERDICT_STYLES = {
  spray: 'border-leaf-300 bg-leaf-50 text-leaf-900',
  marginal: 'border-amber-300 bg-amber-50 text-amber-950',
  not_worth: 'border-red-300 bg-red-50 text-red-900',
  no_spray: 'border-leaf-300 bg-leaf-50 text-leaf-900',
}

const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 })

function loadSaved() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null')
    return saved && typeof saved === 'object' ? { ...DEFAULTS, ...saved, harvest: '' } : DEFAULTS
  } catch {
    return DEFAULTS
  }
}

function toNumber(value) {
  if (value === '' || value == null) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : NaN
}

function componentText(component, perTank) {
  const amount = perTank ? component.per_tank : component.total
  const unit = perTank ? component.unit : component.total_unit
  return `${amount} ${unit}${component.what ? ` ${component.what}` : ''}`
}

/** Every spray round plus a rescan before round 2, as calendar events with the tank mix. */
function sprayEvents(plan) {
  const active = plan.rounds.filter((round) => !round.blocked)
  const events = active.map((round) => {
    const product = plan.chemical_products.find((item) => item.name === round.product)
    const mix = product?.measurable
      ? `Mix ${product.components.map((c) => componentText(c, true)).join(' + ')} per ${plan.tank_litres} L tank (${plan.tanks} tanks for the field).`
      : `Dose: ${product?.dose || 'see the product label'}.`
    const harvest =
      round.safe_to_harvest_from && plan.harvest.date ? ` Harvest is safe from ${formatDate(round.safe_to_harvest_from)}.` : ''
    return {
      date: round.date,
      title: `Spray round ${round.round}: ${round.product}`,
      description: `${plan.crop} - ${plan.disease}. ${mix}${harvest} ${plan.safety_note}`,
    }
  })
  if (active.length) {
    events.push({
      date: addDays(active[0].date, RESCAN_AFTER_DAYS),
      title: `Rescan the ${plan.crop.toLowerCase()} field in CropDoc`,
      description:
        'Photograph the same plants and choose the field on the Detect page. CropDoc compares the damage with the ' +
        'scan before spraying and tells you whether the treatment is working.',
    })
  }
  return events
}

/**
 * Turns "2.5 g/L" into what a farmer measures, prices the programme, says
 * whether it pays off and blocks any spray that would break the pre-harvest interval.
 */
export default function SprayCalculator({ diseaseClass, severityLevel, preferOrganic = false, riskScore }) {
  const [form, setForm] = useState(loadSaved)
  const [plan, setPlan] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)
  const requestRef = useRef(null)

  const update = (key, value) => setForm((current) => ({ ...current, [key]: value }))
  const updatePrice = (name, value) =>
    setForm((current) => ({ ...current, prices: { ...current.prices, [name]: value } }))

  // Remember the farm's numbers (not the harvest date) for the next diagnosis.
  useEffect(() => {
    try {
      const { harvest, ...rest } = form // eslint-disable-line no-unused-vars
      localStorage.setItem(STORAGE_KEY, JSON.stringify(rest))
    } catch {
      /* storage unavailable - the calculator still works */
    }
  }, [form])

  const validation = useMemo(() => {
    const area = toNumber(form.area)
    if (area == null || Number.isNaN(area) || area <= 0) return 'Enter the field size.'
    if (area > 10000) return 'Field size looks too large.'
    const tank = toNumber(form.tank)
    if (tank == null || Number.isNaN(tank) || tank < 1) return 'Enter the tank size in litres.'
    const water = toNumber(form.water)
    if (water == null || Number.isNaN(water) || water < 20 || water > 1000)
      return 'Spray volume should be 20-1000 litres per acre.'
    for (const key of ['cropValue', 'appCost']) {
      const value = toNumber(form[key])
      if (Number.isNaN(value) || (value != null && value < 0)) return 'Money values must be positive numbers.'
    }
    for (const value of Object.values(form.prices)) {
      const price = toNumber(value)
      if (Number.isNaN(price) || (price != null && price < 0)) return 'Prices must be positive numbers.'
    }
    return null
  }, [form])

  useEffect(() => {
    if (!diseaseClass || validation) {
      setPlan(null)
      setLoading(false)
      return undefined
    }
    const prices = {}
    Object.entries(form.prices).forEach(([name, value]) => {
      const price = toNumber(value)
      if (price != null && !Number.isNaN(price)) prices[name] = price
    })
    const payload = {
      class_name: diseaseClass,
      severity_level: severityLevel || 'Moderate',
      prefer_organic: preferOrganic,
      area: toNumber(form.area),
      area_unit: form.unit,
      tank_litres: toNumber(form.tank),
      water_l_per_acre: toNumber(form.water),
      prices,
      crop_value_per_acre: toNumber(form.cropValue),
      application_cost_per_acre: toNumber(form.appCost) ?? 0,
      harvest_date: form.harvest || null,
      risk_score: Number.isFinite(riskScore) ? riskScore : null,
    }

    setLoading(true)
    const timer = setTimeout(() => {
      requestRef.current?.abort()
      const controller = new AbortController()
      requestRef.current = controller
      sprayApi
        .plan(payload, { signal: controller.signal })
        .then((data) => {
          setPlan(data)
          setError(null)
        })
        .catch((requestError) => {
          if (controller.signal.aborted) return
          setError(readableError(requestError))
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false)
        })
    }, 400)
    return () => clearTimeout(timer)
  }, [diseaseClass, severityLevel, preferOrganic, riskScore, form, validation])

  useEffect(() => () => requestRef.current?.abort(), [])

  const economics = plan?.economics
  const priceable = (plan?.chemical_products || []).filter((p) => p.measurable)

  return (
    <section className="card-padded no-print" aria-labelledby="spray-title">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 id="spray-title" className="section-title">
            <Calculator className="h-4 w-4 text-leaf-600" aria-hidden="true" />
            Spray calculator
          </h3>
          <p className="mt-1 text-sm text-slate-600">
            Exact quantities for your tank, the cost, whether spraying pays off, and harvest-safe dates.
          </p>
        </div>
        {loading && <Spinner className="h-5 w-5 text-leaf-600" />}
      </div>

      {/* Inputs */}
      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label htmlFor="spray-area" className="label">Field size</label>
          <div className="flex gap-2">
            <input id="spray-area" type="number" min="0" step="any" inputMode="decimal" className="input"
              value={form.area} onChange={(e) => update('area', e.target.value)} />
            <select aria-label="Area unit" className="input w-auto" value={form.unit}
              onChange={(e) => update('unit', e.target.value)}>
              {UNITS.map((u) => <option key={u.value} value={u.value}>{u.label}</option>)}
            </select>
          </div>
        </div>
        <div>
          <label htmlFor="spray-tank" className="label">Tank size (litres)</label>
          <input id="spray-tank" type="number" min="1" step="any" inputMode="decimal" className="input"
            value={form.tank} onChange={(e) => update('tank', e.target.value)} />
        </div>
        <div>
          <label htmlFor="spray-water" className="label">Water per acre (litres)</label>
          <input id="spray-water" type="number" min="20" step="any" inputMode="decimal" className="input"
            value={form.water} onChange={(e) => update('water', e.target.value)} />
        </div>
        <div>
          <label htmlFor="spray-harvest" className="label">
            Harvest date <span className="font-normal text-slate-400">(optional)</span>
          </label>
          <input id="spray-harvest" type="date" className="input" value={form.harvest}
            onChange={(e) => update('harvest', e.target.value)} />
        </div>
        <div>
          <label htmlFor="spray-value" className="label">
            Crop value per acre (₹) <span className="font-normal text-slate-400">(optional)</span>
          </label>
          <input id="spray-value" type="number" min="0" step="any" inputMode="decimal" placeholder="e.g. 150000"
            className="input" value={form.cropValue} onChange={(e) => update('cropValue', e.target.value)} />
        </div>
        <div>
          <label htmlFor="spray-labour" className="label">
            Labour per acre per round (₹) <span className="font-normal text-slate-400">(optional)</span>
          </label>
          <input id="spray-labour" type="number" min="0" step="any" inputMode="decimal" placeholder="e.g. 300"
            className="input" value={form.appCost} onChange={(e) => update('appCost', e.target.value)} />
        </div>
      </div>

      {validation && <p className="mt-3 text-sm font-medium text-amber-800">{validation}</p>}
      {error && !validation && <p className="mt-3 text-sm font-medium text-red-700">{error}</p>}

      {plan && !validation && (
        <div className="mt-5 space-y-5">
          {/* Water and tanks */}
          <div className="flex flex-wrap gap-3">
            <div className="flex items-center gap-2 rounded-xl bg-sky-50 px-3 py-2 text-sm text-sky-900">
              <Droplets className="h-4 w-4" aria-hidden="true" />
              <span><strong>{plan.water_litres} L</strong> of spray per round</span>
            </div>
            <div className="rounded-xl bg-sky-50 px-3 py-2 text-sm text-sky-900">
              <strong>{plan.tanks}</strong> tank{plan.tanks === 1 ? '' : 's'} of {plan.tank_litres} L
            </div>
          </div>

          {!plan.spray_required ? (
            <p className="flex items-start gap-2 rounded-xl bg-leaf-50 p-3 text-sm text-leaf-900">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              No chemical spray is needed for this result.
            </p>
          ) : (
            <>
              {/* What to mix */}
              <div className="overflow-x-auto">
                <table className="w-full min-w-[34rem] text-left text-sm">
                  <thead>
                    <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                      <th className="py-2 pr-3 font-semibold">Product</th>
                      <th className="py-2 pr-3 font-semibold">Per {plan.tank_litres} L tank</th>
                      <th className="py-2 pr-3 font-semibold">Whole field</th>
                      <th className="py-2 pr-3 font-semibold">Price (₹)</th>
                      <th className="py-2 font-semibold">Harvest wait</th>
                    </tr>
                  </thead>
                  <tbody>
                    {plan.chemical_products.map((product) => (
                      <tr key={product.name} className="border-b border-slate-100 align-top">
                        <td className="py-2 pr-3 font-medium text-slate-800">{product.name}</td>
                        {product.measurable ? (
                          <>
                            <td className="py-2 pr-3 tabular-nums">{product.components.map((c) => componentText(c, true)).join(' + ')}</td>
                            <td className="py-2 pr-3 tabular-nums">{product.components.map((c) => componentText(c, false)).join(' + ')}</td>
                          </>
                        ) : (
                          <td colSpan={2} className="py-2 pr-3 text-xs text-slate-500">{product.note} ({product.dose})</td>
                        )}
                        <td className="py-2 pr-3">
                          {product.measurable ? (
                            <label className="flex items-center gap-1">
                              <span className="sr-only">Price of {product.name}</span>
                              <input type="number" min="0" step="any" inputMode="decimal" className="input w-24 py-1"
                                placeholder={`per ${product.components[0].price_unit}`}
                                value={form.prices[product.name] ?? ''}
                                onChange={(e) => updatePrice(product.name, e.target.value)} />
                              <span className="text-xs text-slate-500">/{product.components[0].price_unit}</span>
                            </label>
                          ) : (
                            <span className="text-xs text-slate-400">-</span>
                          )}
                        </td>
                        <td className="py-2 text-xs">
                          {product.phi_days != null ? `${product.phi_days} days` : 'See label'}
                          {product.harvest_safe === false && (
                            <span className="mt-1 block font-semibold text-red-700">Too close to harvest</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Calendar */}
              <div>
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <p className="flex items-center gap-1.5 text-sm font-semibold text-slate-800">
                    <CalendarClock className="h-4 w-4 text-leaf-600" aria-hidden="true" />
                    Spray calendar
                  </p>
                  {plan.rounds.some((round) => !round.blocked) && (
                    <button
                      type="button"
                      className="btn-secondary px-3 py-1.5 text-xs"
                      onClick={() => downloadCalendar(`cropdoc-spray-plan-${plan.rounds[0].date}.ics`, sprayEvents(plan))}
                      title="Download the rounds and a rescan reminder for your phone's calendar"
                    >
                      <CalendarPlus className="h-4 w-4" aria-hidden="true" />
                      Add to my calendar
                    </button>
                  )}
                </div>
                <ol className="space-y-1.5">
                  {plan.rounds.map((round) => (
                    <li key={round.round}
                      className={`flex flex-wrap items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm ${round.blocked ? 'bg-red-50 text-red-900' : 'bg-slate-50 text-slate-800'}`}>
                      <span className="flex items-center gap-2">
                        <span className="font-semibold tabular-nums">Round {round.round}</span>
                        <span className="text-slate-500">{formatDate(round.date)}</span>
                      </span>
                      {round.blocked ? (
                        <span className="flex items-center gap-1 text-xs font-semibold"><Ban className="h-3.5 w-3.5" aria-hidden="true" />{round.note}</span>
                      ) : (
                        <span className="text-right text-xs">
                          <span className="font-semibold">{round.product}</span>
                          {round.swapped_for_harvest && <span className="ml-1 text-amber-700">(swapped - shorter harvest wait)</span>}
                          {round.cost != null && <span className="ml-2 tabular-nums text-slate-500">{inr.format(round.cost)}</span>}
                          {round.safe_to_harvest_from && plan.harvest.date && (
                            <span className="block text-slate-500">harvest safe from {formatDate(round.safe_to_harvest_from)}</span>
                          )}
                        </span>
                      )}
                    </li>
                  ))}
                </ol>
              </div>

              {plan.harvest.warnings.length > 0 && (
                <ul className="space-y-1.5">
                  {plan.harvest.warnings.map((warning) => (
                    <li key={warning} className="flex items-start gap-2 rounded-xl border border-red-200 bg-red-50 p-2.5 text-sm text-red-900">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                      {warning}
                    </li>
                  ))}
                </ul>
              )}

              {/* Cost */}
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl bg-slate-50 px-3 py-2 text-sm">
                <IndianRupee className="h-4 w-4 text-slate-500" aria-hidden="true" />
                <span>Products <strong className="tabular-nums">{inr.format(plan.cost.products)}</strong></span>
                <span>Labour <strong className="tabular-nums">{inr.format(plan.cost.application)}</strong></span>
                <span>Total <strong className="tabular-nums">{inr.format(plan.cost.total)}</strong></span>
                {!plan.cost.complete && priceable.length > 0 && (
                  <span className="text-xs text-amber-800">Add prices for: {plan.cost.missing_prices.join(', ')}</span>
                )}
              </div>
            </>
          )}

          {/* Is it worth it? */}
          {economics && (
            <div className={`rounded-2xl border p-4 ${VERDICT_STYLES[economics.verdict] || 'border-slate-200 bg-white text-slate-800'}`}>
              <p className="text-xs font-bold uppercase tracking-wide opacity-70">Is it worth spraying?</p>
              <p className="mt-1 font-display text-lg font-bold">{economics.headline}</p>
              <p className="mt-1 text-sm">{economics.detail}</p>
              {economics.value_saved != null && (
                <dl className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
                  <div><dt className="text-xs opacity-70">Loss if untreated</dt><dd className="font-semibold tabular-nums">{inr.format(economics.expected_loss_without_spray)}</dd></div>
                  <div><dt className="text-xs opacity-70">Crop saved</dt><dd className="font-semibold tabular-nums">{inr.format(economics.value_saved)}</dd></div>
                  <div><dt className="text-xs opacity-70">Programme cost</dt><dd className="font-semibold tabular-nums">{inr.format(economics.programme_cost)}</dd></div>
                  {economics.ratio != null && (
                    <div><dt className="text-xs opacity-70">Return per ₹1</dt><dd className="font-semibold tabular-nums">₹{economics.ratio}</dd></div>
                  )}
                </dl>
              )}
              <details className="mt-3 text-xs">
                <summary className="cursor-pointer font-semibold">How this is estimated</summary>
                <ul className="mt-1.5 list-disc space-y-0.5 pl-5">
                  {economics.assumptions.map((a) => <li key={a}>{a}</li>)}
                </ul>
              </details>
            </div>
          )}

          {plan.organic_products.some((p) => p.measurable) && (
            <div>
              <p className="mb-1.5 text-sm font-semibold text-slate-800">Organic options per {plan.tank_litres} L tank</p>
              <ul className="grid gap-1.5 sm:grid-cols-2">
                {plan.organic_products.filter((p) => p.measurable).map((p) => (
                  <li key={p.name} className="rounded-xl bg-leaf-50 px-3 py-2 text-sm text-leaf-900">
                    <span className="font-medium">{p.name}</span>: {p.components.map((c) => componentText(c, true)).join(' + ')}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <p className="text-xs text-slate-500">{plan.safety_note}</p>
        </div>
      )}
    </section>
  )
}
