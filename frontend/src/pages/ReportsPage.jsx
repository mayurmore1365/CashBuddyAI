import { useEffect, useState } from 'react'
import { Download, FileBarChart2, FileText } from 'lucide-react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { MetricCard, PageHeader, Spinner } from '../components/UI'
import api from '../services/api'
import { formatINR } from '../utils/format'

export default function ReportsPage() {
  const [period, setPeriod] = useState('monthly')
  const [startDate, setStartDate] = useState('')
  const [endDate, setEndDate] = useState('')
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)

  const buildQuery = () => {
    const q = new URLSearchParams({ period })
    if (period === 'custom' && startDate && endDate) {
      q.set('start_date', startDate)
      q.set('end_date', endDate)
    }
    return q.toString()
  }

  useEffect(() => {
    if (period === 'custom' && (!startDate || !endDate)) return
    setLoading(true)
    api.get(`/reports/monthly?${buildQuery()}`)
      .then((res) => setReport(res.data))
      .finally(() => setLoading(false))
  }, [period, startDate, endDate])

  const downloadFile = async (format) => {
    const res = await api.get(`/reports/export/${format}?${buildQuery()}`, { responseType: 'blob' })
    const url = window.URL.createObjectURL(new Blob([res.data]))
    const a = document.createElement('a')
    a.href = url
    a.download = `cashbuddy-${period}-report.${format}`
    a.click()
    window.URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Insights"
        subtitle="Generate and download financial summaries directly from your database."
        actions={
          <>
            <button onClick={() => downloadFile('csv')} className="btn-secondary">
              <Download className="h-4 w-4" /> Export CSV
            </button>
            <button onClick={() => downloadFile('pdf')} className="btn-primary">
              <FileText className="h-4 w-4" /> Export PDF
            </button>
          </>
        }
      />

      <div className="card p-4 flex flex-wrap items-center gap-3">
        {['weekly', 'monthly', 'quarterly', 'yearly', 'custom'].map((p) => (
          <button
            key={p}
            onClick={() => setPeriod(p)}
            className={`px-3.5 py-2 rounded-xl text-xs font-semibold capitalize transition ${
              period === p ? 'bg-navy-900 dark:bg-blue-600 text-white' : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
            }`}
          >
            {p}
          </button>
        ))}
        {period === 'custom' && (
          <div className="flex items-center gap-2 ml-auto">
            <input type="date" className="input py-1.5 text-xs" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            <span className="text-xs text-slate-400">to</span>
            <input type="date" className="input py-1.5 text-xs" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
          </div>
        )}
      </div>

      {loading || !report ? (
        <Spinner label="Compiling financial report..." />
      ) : (
        <>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <MetricCard label="Total Income" value={formatINR(report.total_income)} tone="positive" icon={FileBarChart2} />
            <MetricCard label="Total Expenses" value={formatINR(report.total_expenses)} tone="negative" icon={FileBarChart2} />
            <MetricCard label="Net Savings" value={formatINR(report.net_savings)} tone={report.net_savings >= 0 ? 'positive' : 'negative'} icon={FileBarChart2} />
            <MetricCard label="Savings Rate" value={`${report.savings_rate.toFixed(1)}%`} sub={`${report.transaction_count} transactions`} icon={FileBarChart2} />
          </div>

          <div className="grid lg:grid-cols-12 gap-5">
            <div className="lg:col-span-7 card p-6">
              <h2 className="text-base font-bold mb-1">Category Spending</h2>
              <p className="text-xs text-slate-500 mb-4">{report.label}</p>
              {report.category_breakdown.length === 0 ? (
                <p className="text-sm text-slate-400 py-14 text-center">No expenses in this period.</p>
              ) : (
                <div className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={report.category_breakdown} layout="vertical" margin={{ left: 30 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                      <XAxis type="number" tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${v >= 1000 ? `${(v / 1000).toFixed(0)}k` : v}`} />
                      <YAxis type="category" dataKey="category" tick={{ fontSize: 11 }} width={100} />
                      <Tooltip formatter={(val) => formatINR(val)} />
                      <Bar dataKey="amount" fill="#1e3a8a" radius={[0, 6, 6, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            <div className="lg:col-span-5 card p-6">
              <h2 className="text-base font-bold mb-4">Report Highlights</h2>
              <div className="space-y-3 text-sm">
                <div className="flex justify-between py-2 border-b border-slate-100 dark:border-slate-800">
                  <span className="text-slate-500">Period</span>
                  <span className="font-semibold">{report.start_date} → {report.end_date}</span>
                </div>
                <div className="flex justify-between py-2 border-b border-slate-100 dark:border-slate-800">
                  <span className="text-slate-500">Active Subscriptions</span>
                  <span className="font-semibold">{report.active_subscriptions_count}</span>
                </div>
                <div className="flex justify-between py-2 border-b border-slate-100 dark:border-slate-800">
                  <span className="text-slate-500">Monthly Recurring Total</span>
                  <span className="font-semibold">{formatINR(report.monthly_recurring_total)}</span>
                </div>
                {report.budget_performance?.length > 0 && (
                  <div className="pt-2">
                    <p className="label">Budget Performance</p>
                    <div className="space-y-2 mt-2">
                      {report.budget_performance.map((b) => (
                        <div key={b.category} className="flex justify-between text-xs">
                          <span>{b.category}</span>
                          <span className="font-semibold">{formatINR(b.spent)} / {formatINR(b.budget)} ({b.utilization_pct.toFixed(0)}%)</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
