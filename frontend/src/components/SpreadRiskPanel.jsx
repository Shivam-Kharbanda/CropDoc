import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { CloudRain, Droplets, Info, SprayCan, Thermometer, TrendingUp, Wind } from 'lucide-react'
import { formatDate, parseDay, riskStyle } from '../utils/format'
import { SemiGauge } from './ui'

const COMPONENT_META = {
  temperature: { label: 'Temperature', icon: Thermometer },
  moisture: { label: 'Humidity / rain', icon: Droplets },
  wetness: { label: 'Leaf wetness', icon: CloudRain },
  wind: { label: 'Wind dispersal', icon: Wind },
}

/** Weather-driven spread risk: today's index, the 5-day outlook and a spray window. */
export default function SpreadRiskPanel({ risk }) {
  if (!risk) return null

  if (!risk.applicable) {
    return (
      <section className="card-padded">
        <h3 className="section-title">
          <TrendingUp className="h-4 w-4 text-leaf-600" aria-hidden="true" />
          Weather-based spread risk
        </h3>
        <p className="mt-3 flex items-start gap-2 rounded-xl bg-slate-50 p-3 text-sm text-slate-600">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-slate-400" aria-hidden="true" />
          {risk.reason}
        </p>
      </section>
    )
  }

  const style = riskStyle(risk.risk_level)
  const chartData = (risk.outlook || []).map((day) => ({
    date: parseDay(day.date).toLocaleDateString(undefined, { weekday: 'short' }),
    score: day.risk_score,
    level: day.risk_level,
    rain: day.rain_total_mm,
    temp: day.temp_avg_c,
    humidity: day.humidity_max_pct,
  }))

  return (
    <section className="card-padded">
      <h3 className="section-title">
        <TrendingUp className="h-4 w-4 text-leaf-600" aria-hidden="true" />
        Weather-based spread risk
      </h3>

      <div className="mt-4 flex flex-col items-center gap-4 rounded-2xl bg-slate-50 p-4 sm:flex-row sm:gap-6">
        <SemiGauge value={risk.risk_score} size={188} strokeWidth={15} color={style.hex}>
          <span className="font-display text-3xl font-extrabold leading-none text-slate-900">
            {Math.round(risk.risk_score)}
          </span>
          <span className="mt-0.5 text-[10px] font-bold uppercase tracking-wide text-slate-400">out of 100</span>
        </SemiGauge>

        <div className="min-w-0 text-center sm:text-left">
          <span className={`badge ${style.bg} ${style.text} text-sm`}>{risk.risk_level} risk</span>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">{risk.response_explanation}</p>
        </div>
      </div>

      {/* Why the score is what it is */}
      {risk.components && (
        <div className="mt-5">
          <p className="mb-2.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
            Contributing factors
          </p>
          <div className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
            {Object.entries(risk.components).map(([key, value]) => {
              const meta = COMPONENT_META[key] || { label: key, icon: Info }
              const Icon = meta.icon
              return (
                <div key={key} className="rounded-xl bg-slate-50 p-3">
                  <div className="flex items-center justify-between text-slate-500">
                    <Icon className="h-4 w-4" aria-hidden="true" />
                    <span className="font-display text-sm font-bold text-slate-800">{Math.round(value * 100)}%</span>
                  </div>
                  <p className="mt-1.5 text-[11px] leading-tight text-slate-500">{meta.label}</p>
                  <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-200">
                    <div className="h-full rounded-full bg-leaf-500 transition-all duration-500" style={{ width: `${value * 100}%` }} />
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* 5-day outlook */}
      {chartData.length > 0 && (
        <div className="mt-6">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
            5-day outlook
          </p>
          <div className="h-44">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 5, right: 5, bottom: 0, left: -22 }}>
                <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} axisLine={false} tickLine={false} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                <Tooltip
                  cursor={{ fill: 'rgba(148,163,184,0.12)' }}
                  contentStyle={{
                    borderRadius: 10,
                    border: '1px solid #e2e8f0',
                    fontSize: 12,
                    boxShadow: '0 4px 12px rgba(0,0,0,0.08)',
                  }}
                  formatter={(value, _name, entry) => [
                    `${value}/100 (${entry.payload.level})`,
                    'Risk',
                  ]}
                  labelFormatter={(label, payload) => {
                    const point = payload?.[0]?.payload
                    return point
                      ? `${label} · ${point.temp}°C · ${point.humidity}% RH · ${point.rain} mm`
                      : label
                  }}
                />
                <Bar dataKey="score" radius={[5, 5, 0, 0]}>
                  {chartData.map((entry) => (
                    <Cell key={entry.date} fill={riskStyle(entry.level).hex} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {/* Spray window */}
      {risk.recommended_spray_window?.date && (
        <div className="mt-4 rounded-2xl border border-sky-200 bg-sky-50 p-3.5">
          <p className="flex items-center gap-2 text-sm font-semibold text-sky-900">
            <SprayCan className="h-4 w-4" aria-hidden="true" />
            Best spray window: {formatDate(risk.recommended_spray_window.date, { weekday: 'short', year: undefined })}
          </p>
          <p className="mt-1 text-xs text-sky-800">{risk.recommended_spray_window.note}</p>
          <div className="mt-2 flex flex-wrap gap-3 text-xs text-sky-700">
            <span className="inline-flex items-center gap-1">
              <CloudRain className="h-3.5 w-3.5" /> {risk.recommended_spray_window.rain_total_mm} mm
            </span>
            <span className="inline-flex items-center gap-1">
              <Wind className="h-3.5 w-3.5" /> {risk.recommended_spray_window.wind_avg_ms} m/s
            </span>
          </div>
        </div>
      )}

      {risk.advice?.length > 0 && (
        <ul className="mt-4 space-y-2 border-t border-slate-100 pt-4">
          {risk.advice.map((message) => (
            <li key={message} className="flex items-start gap-2 text-sm text-slate-700">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-leaf-500" aria-hidden="true" />
              {message}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
