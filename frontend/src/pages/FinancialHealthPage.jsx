import { useEffect, useState } from 'react'
import { HeartPulse, Lightbulb } from 'lucide-react'
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AlertBanner, Badge, PageHeader, Spinner } from '../components/UI'
import api from '../services/api'

export default function FinancialHealthPage() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    api.get('/financial-health')
      .then((res) => setData(res.data))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <Spinner label="Evaluating your financial health score..." />
  if (!data) return <AlertBanner type="error">Unable to load Financial Health Score.</AlertBanner>

  const scoreColor =
    !data.has_sufficient_data
      ? 'text-slate-400'
      : data.overall_score >= 80
      ? 'text-emerald-600'
      : data.overall_score >= 60
      ? 'text-blue-600'
      : data.overall_score >= 40
      ? 'text-amber-500'
      : 'text-red-600'

  const bandVariant =
    data.band === 'Strong' ? 'green' : data.band === 'Good' ? 'blue' : data.band === 'Needs Improvement' ? 'amber' : data.band === 'At Risk' ? 'red' : 'slate'

  const components = Object.entries(data.components || {})

  return (
    <div className="space-y-6">
      <PageHeader
        title="Financial Health Score"
        subtitle="Transparent, weighted 0–100 educational wellness indicator calculated from your tracked financial habits."
      />

      <AlertBanner type="info" title="Important Disclaimer">{data.disclaimer}</AlertBanner>

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Overall Score Card */}
        <div className="lg:col-span-4 card p-8 flex flex-col items-center justify-center text-center">
          <HeartPulse className={`h-8 w-8 mb-3 ${scoreColor}`} />
          <p className="text-xs font-semibold uppercase tracking-widest text-slate-400">Overall Wellness Score</p>
          <div className={`text-6xl font-black tracking-tight my-3 ${scoreColor}`}>
            {data.has_sufficient_data ? data.overall_score : '—'}
            <span className="text-2xl font-bold text-slate-400">/100</span>
          </div>
          <Badge variant={bandVariant}>{data.band}</Badge>
          <div className="w-full h-3 rounded-full bg-slate-100 dark:bg-slate-800 mt-6 overflow-hidden">
            <div
              className="h-full rounded-full bg-gradient-to-r from-red-500 via-amber-400 to-emerald-500 transition-all duration-500"
              style={{ width: `${data.has_sufficient_data ? data.overall_score : 0}%` }}
            />
          </div>
          <div className="w-full flex justify-between text-[10px] text-slate-400 mt-1.5">
            <span>0 At Risk</span>
            <span>40 Needs Work</span>
            <span>60 Good</span>
            <span>80+ Strong</span>
          </div>
        </div>

        {/* Component Breakdown */}
        <div className="lg:col-span-8 card p-6">
          <h2 className="text-base font-bold mb-4">Component Breakdown (Weighted 100%)</h2>
          <div className="space-y-4">
            {components.map(([key, c]) => (
              <div key={key} className="space-y-1.5">
                <div className="flex items-center justify-between text-sm">
                  <span className="font-semibold text-slate-900 dark:text-white">
                    {c.label} <span className="text-xs font-normal text-slate-400">(Weight: {c.weight}%)</span>
                  </span>
                  <span className="font-bold">
                    {c.available ? `${c.score}/100` : <span className="text-xs font-medium text-slate-400">Insufficient data</span>}
                  </span>
                </div>
                <div className="w-full h-2.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                  {c.available && (
                    <div
                      className={`h-full rounded-full ${c.score >= 80 ? 'bg-emerald-500' : c.score >= 60 ? 'bg-blue-500' : c.score >= 40 ? 'bg-amber-500' : 'bg-red-500'}`}
                      style={{ width: `${c.score}%` }}
                    />
                  )}
                </div>
                <p className="text-xs text-slate-500">{c.detail}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recommendations & History */}
      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-6 card p-6">
          <h2 className="text-base font-bold flex items-center gap-2 mb-4">
            <Lightbulb className="h-4 w-4 text-amber-500" /> Personalized Improvement Suggestions
          </h2>
          {data.recommendations?.length ? (
            <ul className="space-y-2.5 text-sm text-slate-700 dark:text-slate-300">
              {data.recommendations.map((rec, i) => (
                <li key={i} className="rounded-xl bg-slate-50 dark:bg-slate-800/50 px-4 py-3 border border-slate-100 dark:border-slate-800">
                  {rec}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-emerald-600">Great habits! Keep monitoring budgets and savings consistently.</p>
          )}
        </div>

        <div className="lg:col-span-6 card p-6">
          <h2 className="text-base font-bold mb-4">Score History</h2>
          {data.history?.length ? (
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data.history}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="score" name="Health Score" stroke="#10b981" strokeWidth={2.5} dot={{ r: 4 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          ) : (
            <p className="text-sm text-slate-400 py-10 text-center">Score history will appear here over time as you track finances.</p>
          )}
        </div>
      </div>
    </div>
  )
}
