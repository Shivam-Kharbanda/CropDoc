import { useEffect, useMemo, useState } from 'react'
import {
  AlertOctagon,
  Beaker,
  CalendarClock,
  Check,
  ChevronDown,
  Leaf,
  ListChecks,
  ShieldCheck,
  Sprout,
  TriangleAlert,
} from 'lucide-react'
import { Tabs } from './ui'

const URGENCY_STYLES = {
  none: 'border-leaf-200 bg-leaf-50 text-leaf-800',
  low: 'border-yellow-200 bg-yellow-50 text-yellow-900',
  high: 'border-orange-200 bg-orange-50 text-orange-900',
  critical: 'border-red-200 bg-red-50 text-red-900',
}

const URGENCY_TEXT = {
  none: 'No action needed',
  low: 'Act within a week',
  high: 'Act within 3 days',
  critical: 'Act today',
}

function Section({ icon: Icon, title, children, tone = 'text-leaf-600' }) {
  return (
    <div>
      <h4 className="section-title mb-3 text-sm">
        <Icon className={`h-4 w-4 ${tone}`} aria-hidden="true" />
        {title}
      </h4>
      {children}
    </div>
  )
}

/** Responsive product table: a real table on desktop, stacked cards on mobile. */
function ProductTable({ items, columns }) {
  if (!items?.length) return null
  return (
    <>
      <div className="hidden overflow-x-auto sm:block">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 text-left text-xs uppercase tracking-wide text-slate-500">
              {columns.map((column) => (
                <th key={column.key} className="pb-2 pr-4 font-semibold">
                  {column.header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {items.map((item, index) => (
              <tr key={`${item.name}-${index}`} className="align-top transition-colors hover:bg-slate-50">
                {columns.map((column) => (
                  <td key={column.key} className="py-2.5 pr-4 text-slate-700">
                    {column.key === 'name' ? (
                      <span className="font-semibold text-slate-900">{item[column.key] || '-'}</span>
                    ) : (
                      item[column.key] || '-'
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <ul className="space-y-2.5 sm:hidden">
        {items.map((item, index) => (
          <li key={`${item.name}-${index}`} className="rounded-xl border border-slate-200 p-3">
            <p className="text-sm font-semibold text-slate-900">{item.name}</p>
            <dl className="mt-1.5 space-y-1 text-xs">
              {columns
                .filter((column) => column.key !== 'name')
                .map((column) => (
                  <div key={column.key} className="flex gap-2">
                    <dt className="shrink-0 font-medium text-slate-500">{column.header}:</dt>
                    <dd className="text-slate-700">{item[column.key] || '-'}</dd>
                  </div>
                ))}
            </dl>
          </li>
        ))}
      </ul>
    </>
  )
}

export default function TreatmentPlan({ recommendation }) {
  const [showAll, setShowAll] = useState(false)
  const [checked, setChecked] = useState(() => new Set())
  const [activeTab, setActiveTab] = useState('all')

  // A fresh recommendation (new scan, or a different severity picked) should not
  // inherit checkmarks or the active tab from whatever was shown before it.
  useEffect(() => {
    setChecked(new Set())
    setActiveTab('all')
  }, [recommendation])

  const tabs = useMemo(() => {
    const list = [{ value: 'all', label: 'Complete plan' }]
    if (recommendation?.immediate_actions?.length) list.push({ value: 'immediate', label: 'Do now' })
    if (recommendation?.chemical_treatments?.length || recommendation?.organic_treatments?.length) {
      list.push({ value: 'products', label: 'Products' })
    }
    if (recommendation?.spray_schedule?.required) list.push({ value: 'schedule', label: 'Spray schedule' })
    if (recommendation?.prevention?.length) list.push({ value: 'prevention', label: 'Prevention' })
    return list
  }, [recommendation])

  if (!recommendation) return null

  const {
    urgency,
    strategy,
    immediate_actions: immediate,
    chemical_treatments: chemicals,
    organic_treatments: organics,
    fertilizer_recommendations: fertilizers,
    prevention,
    spray_schedule: schedule,
    caution,
    curable,
    all_chemical_options: allChemicals,
  } = recommendation

  const urgencyLevel = urgency?.level || 'high'
  const showsSection = (key) => activeTab === 'all' || activeTab === key
  const doneCount = immediate ? immediate.filter((_, index) => checked.has(index)).length : 0

  function toggleStep(index) {
    setChecked((current) => {
      const next = new Set(current)
      if (next.has(index)) next.delete(index)
      else next.add(index)
      return next
    })
  }

  return (
    <section className="card-padded space-y-6">
      <div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 className="section-title">
            <ListChecks className="h-4 w-4 text-leaf-600" aria-hidden="true" />
            Treatment plan
          </h3>
          <span className={`badge border ${URGENCY_STYLES[urgencyLevel]}`}>
            <AlertOctagon className="h-3.5 w-3.5" aria-hidden="true" />
            {URGENCY_TEXT[urgencyLevel]}
          </span>
        </div>
        <p className="mt-2.5 text-sm leading-relaxed text-slate-600">{strategy}</p>

        {curable === false && (
          <p className="mt-3 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900">
            <TriangleAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              This is a viral disease — an infected plant cannot be cured. Remove it and protect the
              rest of the crop by controlling the insect that spreads it.
            </span>
          </p>
        )}

        {caution && (
          <p className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
            {caution}
          </p>
        )}

        {tabs.length > 2 && (
          <div className="mt-4">
            <Tabs tabs={tabs} active={activeTab} onChange={setActiveTab} />
          </div>
        )}
      </div>

      {showsSection('immediate') && immediate?.length > 0 && (
        <Section icon={ListChecks} title="Do this now">
          <div className="mb-2.5 flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Tap each step once it&apos;s done
            </p>
            <span className="text-xs font-bold text-leaf-700">
              {doneCount} / {immediate.length} done
            </span>
          </div>
          <ol className="space-y-2">
            {immediate.map((action, index) => {
              const isChecked = checked.has(index)
              return (
                <li key={action}>
                  <button
                    type="button"
                    onClick={() => toggleStep(index)}
                    aria-pressed={isChecked}
                    className="flex w-full items-start gap-3 rounded-xl bg-slate-50 p-3 text-left transition-colors hover:bg-slate-100"
                  >
                    <span
                      className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold transition-colors ${
                        isChecked ? 'bg-leaf-600 text-white' : 'bg-white text-slate-500 shadow-inner ring-1 ring-slate-300'
                      }`}
                    >
                      {isChecked ? <Check className="h-3 w-3" /> : index + 1}
                    </span>
                    <span className={`text-sm transition-colors ${isChecked ? 'text-slate-400 line-through' : 'text-slate-700'}`}>
                      {action}
                    </span>
                  </button>
                </li>
              )
            })}
          </ol>
        </Section>
      )}

      {showsSection('products') && chemicals?.length > 0 && (
        <Section icon={Beaker} title="Recommended chemical treatment" tone="text-sky-600">
          <ProductTable
            items={chemicals}
            columns={[
              { key: 'name', header: 'Product' },
              { key: 'dose', header: 'Dose' },
              { key: 'method', header: 'How to apply' },
              { key: 'phi_days', header: 'PHI (days)' },
            ]}
          />
          {allChemicals?.length > chemicals.length && (
            <button
              type="button"
              onClick={() => setShowAll((open) => !open)}
              className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-leaf-700 hover:text-leaf-800"
            >
              <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showAll ? 'rotate-180' : ''}`} />
              {showAll ? 'Hide' : `Show all ${allChemicals.length} registered options`}
            </button>
          )}
          {showAll && (
            <div className="mt-3 rounded-xl bg-slate-50 p-3">
              <ProductTable
                items={allChemicals}
                columns={[
                  { key: 'name', header: 'Product' },
                  { key: 'dose', header: 'Dose' },
                  { key: 'caution', header: 'Caution' },
                ]}
              />
            </div>
          )}
        </Section>
      )}

      {showsSection('products') && organics?.length > 0 && (
        <Section icon={Leaf} title="Organic & biological alternatives">
          <ProductTable
            items={organics}
            columns={[
              { key: 'name', header: 'Product' },
              { key: 'dose', header: 'Dose' },
              { key: 'method', header: 'How to apply' },
              { key: 'notes', header: 'Notes' },
            ]}
          />
        </Section>
      )}

      {showsSection('products') && fertilizers?.length > 0 && (
        <Section icon={Sprout} title="Nutrition support" tone="text-amber-600">
          <ProductTable
            items={fertilizers}
            columns={[
              { key: 'name', header: 'Input' },
              { key: 'purpose', header: 'Why' },
              { key: 'dose', header: 'Dose' },
              { key: 'timing', header: 'When' },
            ]}
          />
        </Section>
      )}

      {showsSection('schedule') && schedule?.required && (
        <Section icon={CalendarClock} title="Spray schedule & safety" tone="text-orange-600">
          <div className="rounded-xl bg-slate-50 p-4">
            <div className="flex flex-wrap gap-4 text-sm">
              <div>
                <p className="text-xs text-slate-500">Interval</p>
                <p className="font-display font-semibold text-slate-800">Every {schedule.interval_days} days</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Rounds</p>
                <p className="font-display font-semibold text-slate-800">{schedule.planned_rounds}</p>
              </div>
              <div>
                <p className="text-xs text-slate-500">Rotate products</p>
                <p className="font-display font-semibold text-slate-800">{schedule.rotate_products ? 'Yes' : 'Not needed'}</p>
              </div>
            </div>
            <p className="mt-3 text-sm text-slate-600">{schedule.note}</p>
            {schedule.safety?.length > 0 && (
              <ul className="mt-3 space-y-1.5 border-t border-slate-200 pt-3">
                {schedule.safety.map((rule) => (
                  <li key={rule} className="flex items-start gap-2 text-xs text-slate-600">
                    <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-leaf-600" aria-hidden="true" />
                    {rule}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Section>
      )}

      {showsSection('prevention') && prevention?.length > 0 && (
        <Section icon={ShieldCheck} title="Prevent it next season">
          <ul className="grid gap-2 sm:grid-cols-2">
            {prevention.map((tip) => (
              <li key={tip} className="flex items-start gap-2 rounded-xl bg-leaf-50/60 p-2.5 text-sm text-slate-700">
                <Leaf className="mt-0.5 h-3.5 w-3.5 shrink-0 text-leaf-600" aria-hidden="true" />
                {tip}
              </li>
            ))}
          </ul>
        </Section>
      )}

      {recommendation.disclaimer && (
        <p className="border-t border-slate-100 pt-4 text-[11px] leading-relaxed text-slate-400">
          <strong className="font-semibold text-slate-500">Disclaimer:</strong>{' '}
          {recommendation.disclaimer}
        </p>
      )}
    </section>
  )
}
