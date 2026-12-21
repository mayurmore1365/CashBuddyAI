import { useEffect, useState } from 'react'
import { Activity, AlertTriangle, ShieldCheck, TrendingUp } from 'lucide-react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AlertBanner, Badge, MetricCard, PageHeader, Spinner } from '../components/UI'
import api from '../services/api'
import { formatINR } from '../utils/format'

export default function CashFlowPage() {
  const [horizon, setHorizon] = useState(30)
  const [forecast, setForecast] = useState(null)
  const [safe, setSafe] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    setLoading(true)
    Promise.all([
      api.get(`/forecast?horizon_days=${horizon}`),
      api.get('/safe-to-spend'),
    ])
      .then(([f, s]) => {
        if (!active) return
        setForecast(f.data)
        setSafe(s.data)
      })
      .catch((err) => active && setError(err?.response?.data?.detail || 'Could not compute forecast.'))
      .finally(() => active && setLoading(false))
    return () => { active = false }
  }, [horizon])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Cash Flow Analysis & Forecasting"
        subtitle="Projected balance, upcoming payment pressure, and Safe-to-Spend breakdown."
        actions={
          <div className="flex bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 rounded-xl p-1">
            {[7, 30, 90].map((d) => (
              <button
                key={d}
                onClick={() => setHorizon(d)}
                className={`px-3.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                  horizon === d ? 'bg-navy-900 dark:bg-blue-600 text-white' : 'text-slate-600 dark:text-slate-400 hover:text-slate-900'
                }`}
              >
                {d === 90 ? '3 Months' : `${d} Days`}
              </button>
            ))}
          </div>
        }
      />

      {error && <AlertBanner type="error">{error}</AlertBanner>}

      {loading || !forecast ? (
        <Spinner label="Computing cash-flow forecast..." />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard label="Starting Balance" value={formatINR(forecast.starting_balance)} icon={Activity} />
            <MetricCard label={`Projected Income (${horizon}d)`} value={formatINR(forecast.projected_income)} tone="positive" icon={TrendingUp} />
            <MetricCard label={`Projected Expenses (${horizon}d)`} value={formatINR(forecast.projected_expenses)} tone="negative" icon={AlertTriangle} />
            <MetricCard
              label={`Expected Balance (${horizon}d)`}
              value={formatINR(forecast.projected_balance)}
              tone={forecast.projected_balance >= 0 ? 'positive' : 'negative'}
              sub={`Confidence: ${forecast.confidence_level}`}
              icon={ShieldCheck}
            />
          </div>

          {forecast.warnings?.map((w, i) => (
            <AlertBanner key={i} type="warning">{w}</AlertBanner>
          ))}

          {/* Forecast Chart */}
          <div className="card p-6">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
              <div>
                <h2 className="text-base font-bold">Projected Balance Trajectory ({horizon} Days)</h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Method: <code className="text-xs bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded">{forecast.method}</code> ·{' '}
                  {forecast.transactions_analyzed} historical transaction(s) analyzed
                </p>
              </div>
              <Badge variant={forecast.confidence_level === 'high' ? 'green' : forecast.confidence_level === 'medium' ? 'blue' : 'amber'}>
                {forecast.confidence_level} confidence
              </Badge>
            </div>
            <div className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={forecast.series}>
                  <defs>
                    <linearGradient id="fcGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#10b981" stopOpacity={0.25} />
                      <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} interval={Math.max(0, Math.floor(forecast.series.length / 8))} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${v >= 1000 || v <= -1000 ? `${(v / 1000).toFixed(0)}k` : v}`} />
                  <Tooltip formatter={(val) => formatINR(val)} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Area type="monotone" dataKey="upper_bound" name="Upper Range" stroke="#94a3b8" strokeDasharray="4 4" fill="transparent" />
                  <Area type="monotone" dataKey="projected_balance" name="Expected Balance" stroke="#10b981" strokeWidth={2.5} fill="url(#fcGrad)" />
                  <Area type="monotone" dataKey="lower_bound" name="Lower Range" stroke="#f59e0b" strokeDasharray="4 4" fill="transparent" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            <p className="text-[11px] text-slate-400 mt-4">{forecast.disclaimer}</p>
          </div>

          {/* Safe-to-Spend Detailed Calculator */}
          {safe && (
            <div className="card p-6">
              <div className="flex flex-wrap items-start justify-between gap-4 mb-5">
                <div>
                  <h2 className="text-lg font-bold">Safe-to-Spend Breakdown</h2>
                  <p className="text-xs text-slate-500 mt-0.5">
                    How much you can reasonably spend over the remaining {safe.days_remaining_in_month} day(s) of the month without affecting commitments.
                  </p>
                </div>
                <div className="text-right">
                  <p className="text-xs font-semibold uppercase text-slate-400">Estimated Safe-to-Spend</p>
                  <p className={`text-3xl font-extrabold ${safe.safe_to_spend >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600'}`}>
                    {formatINR(safe.safe_to_spend)}
                  </p>
                  <p className="text-xs text-slate-500">Suggested daily limit: <strong>{formatINR(safe.suggested_daily_limit)}/day</strong></p>
                </div>
              </div>

              <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 text-sm">
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4">
                  <p className="text-xs text-slate-500">Current Balance</p>
                  <p className="font-bold text-lg mt-1">{formatINR(safe.current_balance)}</p>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4">
                  <p className="text-xs text-slate-500">Upcoming Recurring Bills</p>
                  <p className="font-bold text-lg text-amber-600 mt-1">-{formatINR(safe.reserved_breakdown.upcoming_recurring_payments)}</p>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4">
                  <p className="text-xs text-slate-500">Remaining Essential Budgets</p>
                  <p className="font-bold text-lg text-amber-600 mt-1">-{formatINR(safe.reserved_breakdown.remaining_essential_budgets)}</p>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4">
                  <p className="text-xs text-slate-500">Savings Target Reserve</p>
                  <p className="font-bold text-lg text-blue-600 mt-1">-{formatINR(safe.reserved_breakdown.remaining_savings_target)}</p>
                </div>
              </div>
              <p className="text-[11px] text-slate-400 mt-4">{safe.disclaimer}</p>
            </div>
          )}
        </>
      )}
    </div>
  )
}
