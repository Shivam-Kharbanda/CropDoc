import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  BarChart3,
  Bug,
  Leaf,
  ScanLine,
  ShieldCheck,
  TrendingUp,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { dashboard as dashboardApi, history as historyApi } from '../api/endpoints'
import { readableError } from '../api/client'
import { EmptyState, ErrorBlock, LoadingBlock, SeverityBadge, StatCard, Tabs } from '../components/ui'
import { PageHero } from '../components/Decor'
import ScanImage from '../components/ScanImage'
import ModelInfoCard from '../components/ModelInfoCard'
import LearningCard from '../components/LearningCard'
import { PATHOGEN_LABELS, parseDay, percent, relativeTime, severityStyle } from '../utils/format'

const WINDOWS = [
  { days: 7, label: '7 days' },
  { days: 30, label: '30 days' },
  { days: 90, label: '90 days' },
]

const CROP_COLOURS = ['#16a34a', '#0ea5e9', '#f59e0b', '#8b5cf6', '#ec4899', '#14b8a6', '#f97316', '#64748b']

const tooltipStyle = {
  borderRadius: 10,
  border: '1px solid #e2e8f0',
  fontSize: 12,
  boxShadow: '0 4px 12px rgba(0,0,0,0.08)',
}

export default function Dashboard() {
  const [data, setData] = useState(null)
  const [days, setDays] = useState(30)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [recent, setRecent] = useState(null)

  const load = useCallback(async (windowDays) => {
    setLoading(true)
    setError(null)
    try {
      setData(await dashboardApi.get(windowDays))
    } catch (requestError) {
      setError(readableError(requestError))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(days)
  }, [days, load])

  // Independent of the aggregate window - always the 5 most recent scans.
  useEffect(() => {
    historyApi
      .list({ limit: 5 })
      .then(setRecent)
      .catch(() => setRecent(null))
  }, [])

  if (loading && !data) return <LoadingBlock label="Loading your dashboard..." className="py-24" />
  if (error) return <div className="mx-auto max-w-3xl p-6"><ErrorBlock message={error} onRetry={() => load(days)} /></div>

  if (!data || data.total_scans === 0) {
    return (
      <div className="mx-auto max-w-4xl px-4 py-10">
        <div className="card">
          <EmptyState
            icon={BarChart3}
            title="No scans yet"
            description="Once you analyse a few leaves, this page will show your disease trends, the crops you scan most, and how severe your infections are."
            action={
              <Link to="/detect" className="btn-primary mt-2">
                <ScanLine className="h-4 w-4" />
                Scan your first leaf
              </Link>
            }
          />
        </div>
      </div>
    )
  }

  const timeline = data.timeline.map((point) => ({
    ...point,
    label: parseDay(point.date).toLocaleDateString(undefined, { day: 'numeric', month: 'short' }),
  }))

  const severityData = data.severity_distribution.filter((item) => item.count > 0)
  const cropData = data.crops.slice(0, 8)
  const totalSpark = timeline.map((point) => point.healthy + point.diseased)
  const healthySpark = timeline.map((point) => point.healthy)
  const diseasedSpark = timeline.map((point) => point.diseased)

  return (
    <div className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <PageHero
        eyebrow="Field analytics"
        icon={TrendingUp}
        title="Your field dashboard"
        description={`${data.total_scans} scan${data.total_scans === 1 ? '' : 's'} recorded${
          data.truncated ? ' (showing the most recent 5,000)' : ''
        }`}
        visual={<Tabs tabs={WINDOWS.map((window) => ({ value: window.days, label: window.label }))} active={days} onChange={setDays} />}
      />

      {/* Stat tiles */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard icon={ScanLine} label="Total scans" value={data.total_scans} hint={`${data.scans_in_window} in the last ${days} days`} spark={totalSpark} />
        <StatCard icon={ShieldCheck} label="Healthy leaves" value={data.healthy_count} hint={`${percent(data.healthy_rate, 0)} of all scans`} accent="leaf" spark={healthySpark} />
        <StatCard icon={Bug} label="Diseased leaves" value={data.diseased_count} hint={`${percent(1 - data.healthy_rate, 0)} of all scans`} accent="red" spark={diseasedSpark} />
        <StatCard icon={Activity} label="Avg. severity" value={`${data.average_severity_percentage.toFixed(1)}%`} hint={`Avg. model score ${percent(data.average_confidence, 0)}`} accent="amber" />
      </div>

      {/* Timeline */}
      <section className="card-padded mt-6">
        <h2 className="section-title">
          <TrendingUp className="h-4 w-4 text-leaf-600" aria-hidden="true" />
          Scans over time
        </h2>
        <div className="mt-4 h-64">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={timeline} margin={{ top: 5, right: 5, bottom: 0, left: -20 }}>
              <defs>
                <linearGradient id="healthyFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#16a34a" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#16a34a" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="diseasedFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#f97316" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#f97316" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
              <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} minTickGap={20} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend iconType="circle" wrapperStyle={{ fontSize: 12 }} />
              <Area type="monotone" dataKey="healthy" name="Healthy" stroke="#16a34a" fill="url(#healthyFill)" strokeWidth={2} />
              <Area type="monotone" dataKey="diseased" name="Diseased" stroke="#f97316" fill="url(#diseasedFill)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        {/* Top diseases */}
        <section className="card-padded">
          <h2 className="section-title">
            <Bug className="h-4 w-4 text-orange-500" aria-hidden="true" />
            Most frequent diseases
          </h2>
          {data.top_diseases.length === 0 ? (
            <p className="mt-6 text-center text-sm text-slate-500">
              No diseases detected yet — every scan came back healthy.
            </p>
          ) : (
            <div className="mt-4 h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data.top_diseases} layout="vertical" margin={{ top: 0, right: 16, bottom: 0, left: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
                  <YAxis type="category" dataKey="label" width={130} tick={{ fontSize: 10, fill: '#475569' }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={tooltipStyle} cursor={{ fill: 'rgba(148,163,184,0.12)' }} />
                  <Bar dataKey="count" fill="#f97316" radius={[0, 5, 5, 0]} barSize={16} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        {/* Severity mix */}
        <section className="card-padded">
          <h2 className="section-title">
            <Activity className="h-4 w-4 text-leaf-600" aria-hidden="true" />
            Severity distribution
          </h2>
          <div className="mt-4 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={severityData}
                  dataKey="count"
                  nameKey="level"
                  cx="50%"
                  cy="50%"
                  innerRadius={58}
                  outerRadius={95}
                  paddingAngle={3}
                  label={({ level, count }) => `${level} (${count})`}
                  labelLine={false}
                  style={{ fontSize: 11 }}
                >
                  {severityData.map((entry) => (
                    <Cell key={entry.level} fill={severityStyle(entry.level).hex} />
                  ))}
                </Pie>
                <Tooltip contentStyle={tooltipStyle} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* Crops */}
        <section className="card-padded">
          <h2 className="section-title">
            <Leaf className="h-4 w-4 text-leaf-600" aria-hidden="true" />
            Crops scanned
          </h2>
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={cropData} dataKey="count" nameKey="crop" cx="50%" cy="50%" outerRadius={90} style={{ fontSize: 11 }}>
                  {cropData.map((entry, index) => (
                    <Cell key={entry.crop} fill={CROP_COLOURS[index % CROP_COLOURS.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={tooltipStyle} />
                <Legend iconType="circle" wrapperStyle={{ fontSize: 11 }} />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </section>

        {/* Pathogen types */}
        <section className="card-padded">
          <h2 className="section-title">
            <BarChart3 className="h-4 w-4 text-purple-500" aria-hidden="true" />
            Pathogen types
          </h2>
          {data.pathogen_distribution.length === 0 ? (
            <p className="mt-6 text-center text-sm text-slate-500">Nothing to show yet.</p>
          ) : (
            <ul className="mt-4 space-y-3">
              {data.pathogen_distribution.map((item) => {
                const total = data.pathogen_distribution.reduce((sum, entry) => sum + entry.count, 0)
                const share = total ? (item.count / total) * 100 : 0
                return (
                  <li key={item.pathogen_type}>
                    <div className="mb-1 flex justify-between text-sm">
                      <span className="font-medium text-slate-700">
                        {PATHOGEN_LABELS[item.pathogen_type] || item.pathogen_type}
                      </span>
                      <span className="text-slate-500">{item.count}</span>
                    </div>
                    <div className="h-2 overflow-hidden rounded-full bg-slate-200">
                      <div className="h-full rounded-full bg-purple-500" style={{ width: `${share}%` }} />
                    </div>
                  </li>
                )
              })}
            </ul>
          )}
        </section>
      </div>

      {/* Recent scans */}
      {recent?.items?.length > 0 && (
        <section className="card-padded mt-6">
          <div className="mb-2 flex items-center justify-between">
            <h2 className="section-title">
              <ScanLine className="h-4 w-4 text-leaf-600" aria-hidden="true" />
              Recent scans
            </h2>
            <Link to="/history" className="text-sm font-semibold text-leaf-700 hover:underline">
              View all
            </Link>
          </div>
          <ul className="divide-y divide-slate-100">
            {recent.items.map((item) => (
              <li key={item.id}>
                <Link to={`/history/${item.id}`} className="flex items-center gap-3 rounded-xl py-3 transition-colors hover:bg-slate-50">
                  <ScanImage
                    scanId={item.id}
                    className="h-11 w-11 shrink-0 rounded-xl object-cover"
                    iconClassName="h-5 w-5"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-semibold text-slate-800">{item.disease}</p>
                    <p className="truncate text-xs text-slate-500">
                      {item.crop} · {relativeTime(item.created_at)}
                    </p>
                  </div>
                  {item.severity_level && (
                    <SeverityBadge level={item.severity_level} percentage={item.severity_percentage} className="shrink-0" />
                  )}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <LearningCard />
        <ModelInfoCard showFeedback />
      </div>
    </div>
  )
}
