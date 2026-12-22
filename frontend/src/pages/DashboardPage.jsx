import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ArrowDownRight,
  ArrowUpRight,
  Bot,
  Calendar,
  PiggyBank,
  Plus,
  ShieldCheck,
  Sparkles,
  TrendingDown,
  TrendingUp,
  Upload,
  Wallet,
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
import { AlertBanner, Badge, MetricCard, PageHeader, Spinner } from '../components/UI'
import { usePeriod } from '../context/PeriodContext'
import api from '../services/api'
import { formatINR } from '../utils/format'

const CHART_COLORS = ['#1e3a8a', '#2563eb', '#10b981', '#f97316', '#8b5cf6', '#0ea5e9', '#ec4899', '#64748b']

export default function DashboardPage() {
  const {
    monthOptions,
    selectedPeriod,
    setSelectedPeriod,
    selectedOption: selectedOpt,
    isCurrentMonth,
  } = usePeriod()
  const [summary, setSummary] = useState(null)
  const [charts, setCharts] = useState(null)
  const [insights, setInsights] = useState([])
  const [safe, setSafe] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    const qs = `year=${selectedOpt.year}&month=${selectedOpt.month}`
    setError('')
    Promise.all([
      api.get(`/dashboard/summary?${qs}`),
      api.get(`/dashboard/charts?months=6&${qs}`),
      api.get(`/dashboard/insights?${qs}`),
      api.get('/safe-to-spend'),
    ])
      .then(([s, c, i, st]) => {
        if (!active) return
        setSummary(s.data)
        setCharts(c.data)
        setInsights(i.data?.insights || [])
        setSafe(st.data)
      })
      .catch((err) => {
        if (active) setError(err?.response?.data?.detail || 'Failed to load dashboard data.')
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => { active = false }
  }, [selectedOpt.year, selectedOpt.month])

  if (loading) return <Spinner label="Loading your financial overview..." />

  return (
    <div className="space-y-6">
      <PageHeader
        title={
          <span className="inline-flex flex-wrap items-center gap-3">
            <span>Financial Overview</span>
            <span className="relative inline-flex items-center">
              <Calendar className="h-3.5 w-3.5 text-slate-400 pointer-events-none absolute left-3" />
              <select
                aria-label="Select month"
                value={selectedPeriod}
                onChange={(e) => setSelectedPeriod(e.target.value)}
                className="input py-1.5 pl-8 pr-7 text-sm font-semibold w-auto cursor-pointer"
              >
                {monthOptions.map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </span>
          </span>
        }
        subtitle={summary ? `Live snapshot for ${summary.period_label}` : 'Real-time analytics from your records'}
        actions={
          <>
            <Link to="/imports" className="btn-secondary">
              <Upload className="h-4 w-4" /> Import Statement
            </Link>
            <Link to="/transactions/new" className="btn-primary">
              <Plus className="h-4 w-4" /> Add Transaction
            </Link>
          </>
        }
      />

      {error && <AlertBanner type="error">{error}</AlertBanner>}

      {summary && !summary.has_transactions && (
        <AlertBanner type="info" title="Welcome to CashBuddy AI!">
          You have not added any transactions yet. Start by adding your first income/expense or importing a CSV, XLSX, or text PDF bank statement so your charts and forecasts reflect your real data.
        </AlertBanner>
      )}

      {/* 6 Summary Metric Cards */}
      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
          <MetricCard
            label="Current Balance"
            value={formatINR(summary.current_balance)}
            sub={isCurrentMonth ? 'Available recorded balance' : 'Latest available balance'}
            icon={Wallet}
          />
          <MetricCard
            label="Monthly Income"
            value={formatINR(summary.monthly_income)}
            sub={`Prev month: ${formatINR(summary.previous_month_income)}`}
            icon={ArrowUpRight}
            tone="positive"
          />
          <MetricCard
            label="Monthly Expenses"
            value={formatINR(summary.monthly_expenses)}
            sub={`Prev month: ${formatINR(summary.previous_month_expenses)}`}
            icon={ArrowDownRight}
            tone={summary.monthly_expenses > 0 ? 'negative' : 'default'}
            trend={
              summary.expense_change_pct !== null && (
                <Badge variant={summary.expense_change_pct > 0 ? 'red' : 'green'}>
                  {summary.expense_change_pct > 0 ? '+' : ''}
                  {summary.expense_change_pct.toFixed(1)}%
                </Badge>
              )
            }
          />
          <MetricCard
            label="Monthly Savings"
            value={formatINR(summary.monthly_savings)}
            sub={summary.savings_target > 0 ? `Target: ${formatINR(summary.savings_target)}` : 'Income minus expenses'}
            icon={PiggyBank}
            tone={summary.monthly_savings >= 0 ? 'positive' : 'negative'}
          />
          <MetricCard
            label="Savings Rate"
            value={`${summary.savings_rate.toFixed(1)}%`}
            sub={summary.monthly_income === 0 ? 'Add income to compute rate' : 'Share of income saved'}
            icon={summary.savings_rate >= 20 ? TrendingUp : TrendingDown}
            tone={summary.savings_rate >= 20 ? 'positive' : summary.savings_rate < 0 ? 'negative' : 'default'}
          />
          <MetricCard
            label="Remaining Budget"
            value={formatINR(summary.remaining_budget)}
            sub={summary.total_budget > 0 ? `Of ${formatINR(summary.total_budget)} budgeted` : 'No active budgets yet'}
            icon={ShieldCheck}
          />
        </div>
      )}

      {/* Safe-to-Spend & AI Insights Row */}
      <div className="grid lg:grid-cols-12 gap-5">
        {safe && (
          <div className="lg:col-span-5 card p-6 bg-gradient-to-br from-navy-900 via-navy-800 to-blue-900 text-white border-0 flex flex-col justify-between">
            <div>
              <div className="flex items-center justify-between mb-3">
                <span className="text-xs font-bold uppercase tracking-wider text-emerald-300">
                  Estimated Safe-to-Spend
                </span>
                <Badge variant="blue">{safe.days_remaining_in_month}d left</Badge>
              </div>
              <p className="text-4xl font-extrabold tracking-tight">{formatINR(safe.safe_to_spend)}</p>
              <p className="text-sm text-slate-300 mt-1.5">
                Suggested daily limit: <strong className="text-white">{formatINR(safe.suggested_daily_limit)}/day</strong>
              </p>

              <div className="mt-5 space-y-2 text-xs text-slate-200 border-t border-white/10 pt-4">
                <div className="flex justify-between">
                  <span className="text-slate-300">Upcoming recurring bills</span>
                  <span>-{formatINR(safe.reserved_breakdown.upcoming_recurring_payments)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-300">Remaining essential budgets</span>
                  <span>-{formatINR(safe.reserved_breakdown.remaining_essential_budgets)}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-slate-300">Remaining savings target</span>
                  <span>-{formatINR(safe.reserved_breakdown.remaining_savings_target)}</span>
                </div>
              </div>
            </div>
            <div className="mt-5 flex items-center justify-between gap-2 text-[11px] text-slate-300">
              <span>Educational estimate only</span>
              <Link to="/cash-flow" className="text-emerald-300 font-semibold hover:underline">
                View Cash Flow →
              </Link>
            </div>
          </div>
        )}

        <div className="lg:col-span-7 card p-6 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-emerald-500" />
                <h2 className="text-base font-bold">Personalized Insights</h2>
              </div>
              <Link to="/ai-assistant" className="text-xs font-semibold text-blue-600 dark:text-blue-400 hover:underline flex items-center gap-1">
                <Bot className="h-3.5 w-3.5" /> Ask AI Assistant
              </Link>
            </div>
            <div className="space-y-2.5">
              {insights.map((ins, i) => (
                <div
                  key={i}
                  className="rounded-xl border border-slate-100 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 px-4 py-3 flex items-start justify-between gap-3"
                >
                  <div>
                    <p className="text-sm font-semibold text-slate-900 dark:text-white">{ins.title}</p>
                    <p className="text-xs text-slate-600 dark:text-slate-400 mt-0.5">{ins.message}</p>
                  </div>
                  <Badge variant={ins.severity === 'warning' ? 'amber' : ins.severity === 'success' ? 'green' : 'blue'}>
                    {ins.severity}
                  </Badge>
                </div>
              ))}
            </div>
          </div>
          {summary?.review_inbox_count > 0 && (
            <div className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between text-xs">
              <span className="text-slate-500">
                <strong>{summary.review_inbox_count}</strong> transaction(s) waiting in review inbox
              </span>
              <Link to="/transactions?needs_review=true" className="font-semibold text-blue-600 hover:underline">
                Review now →
              </Link>
            </div>
          )}
        </div>
      </div>

      {/* Charts Grid */}
      {charts && (
        <div className="grid lg:grid-cols-12 gap-5">
          {/* Income vs Expenses */}
          <div className="lg:col-span-7 card p-6">
            <h2 className="text-base font-bold mb-1">Income vs Expenses</h2>
            <p className="text-xs text-slate-500 mb-4">
              {isCurrentMonth ? 'Monthly comparison across the last 6 months' : `6 months ending ${selectedOpt.label}`}
            </p>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={charts.income_vs_expenses}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${v >= 1000 ? `${(v / 1000).toFixed(0)}k` : v}`} />
                  <Tooltip formatter={(val) => formatINR(val)} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="income" name="Income" fill="#10b981" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="expenses" name="Expenses" fill="#1e3a8a" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Spending Breakdown */}
          <div className="lg:col-span-5 card p-6">
            <h2 className="text-base font-bold mb-1">Spending Breakdown</h2>
            <p className="text-xs text-slate-500 mb-4">
              {isCurrentMonth ? 'Current month category distribution' : `${selectedOpt.label} category distribution`}
            </p>
            {charts.spending_breakdown.length === 0 ? (
              <div className="h-72 flex items-center justify-center text-sm text-slate-400">
                {isCurrentMonth ? 'No expenses recorded this month yet.' : `No expenses recorded for ${selectedOpt.label}.`}
              </div>
            ) : (
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={charts.spending_breakdown}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="45%"
                      innerRadius={55}
                      outerRadius={88}
                      paddingAngle={2}
                    >
                      {charts.spending_breakdown.map((entry, idx) => (
                        <Cell key={entry.name} fill={entry.color || CHART_COLORS[idx % CHART_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip formatter={(val) => formatINR(val)} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          {/* Daily Cash Flow Trend */}
          <div className="lg:col-span-7 card p-6">
            <h2 className="text-base font-bold mb-1">
              {isCurrentMonth ? '30-Day Cash Flow Trend' : `Cash Flow Trend (${selectedOpt.label})`}
            </h2>
            <p className="text-xs text-slate-500 mb-4">Daily net cash flow (income − expenses)</p>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={charts.cash_flow_trend}>
                  <defs>
                    <linearGradient id="netFlowGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563eb" stopOpacity={0.25} />
                      <stop offset="95%" stopColor="#2563eb" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 10 }} interval={4} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${v >= 1000 || v <= -1000 ? `${(v / 1000).toFixed(0)}k` : v}`} />
                  <Tooltip formatter={(val) => formatINR(val)} />
                  <Area type="monotone" dataKey="net" name="Net Cash Flow" stroke="#2563eb" strokeWidth={2} fill="url(#netFlowGrad)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Savings Progress */}
          <div className="lg:col-span-5 card p-6">
            <h2 className="text-base font-bold mb-1">Savings vs Target</h2>
            <p className="text-xs text-slate-500 mb-4">Actual net savings compared with your monthly target</p>
            <div className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={charts.savings_progress}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="month" tick={{ fontSize: 12 }} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${v >= 1000 || v <= -1000 ? `${(v / 1000).toFixed(0)}k` : v}`} />
                  <Tooltip formatter={(val) => formatINR(val)} />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  <Bar dataKey="savings" name="Actual Savings" fill="#10b981" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="target" name="Target" fill="#94a3b8" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
