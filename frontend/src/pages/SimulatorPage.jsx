import { useEffect, useState } from 'react'
import { FlaskConical, Play } from 'lucide-react'
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AlertBanner, Badge, PageHeader } from '../components/UI'
import api from '../services/api'
import { formatINR } from '../utils/format'

const PRESETS = [
  { label: 'Reduce Food by ₹1,000/mo', scenario_type: 'reduce_category', monthly_expense_delta: '-1000', one_time_expense: '0', income_change_pct: '0' },
  { label: 'Save ₹3,000 extra/mo', scenario_type: 'monthly_savings', monthly_expense_delta: '0', extra_monthly_savings: '3000', one_time_expense: '0', income_change_pct: '0' },
  { label: 'Buy Laptop (₹60,000)', scenario_type: 'one_time_purchase', monthly_expense_delta: '0', one_time_expense: '60000', income_change_pct: '0' },
  { label: 'Income +10%', scenario_type: 'income_change', monthly_expense_delta: '0', one_time_expense: '0', income_change_pct: '10' },
]

export default function SimulatorPage() {
  const [subs, setSubs] = useState([])
  const [form, setForm] = useState({
    scenario_type: 'one_time_purchase',
    label: 'Buy a Laptop',
    monthly_expense_delta: '0',
    monthly_income_delta: '0',
    income_change_pct: '0',
    one_time_expense: '60000',
    extra_monthly_savings: '0',
    cancelled_subscription_ids: [],
    horizon_months: 6,
  })
  const [result, setResult] = useState(null)
  const [running, setRunning] = useState(false)

  useEffect(() => {
    api.get('/subscriptions').then((r) => setSubs((r.data.items || []).filter((s) => s.status === 'active'))).catch(() => {})
  }, [])

  const runSim = async (override = null) => {
    setRunning(true)
    const payload = override || form
    try {
      const { data } = await api.post('/simulation', {
        ...payload,
        monthly_expense_delta: payload.monthly_expense_delta || '0',
        monthly_income_delta: payload.monthly_income_delta || '0',
        income_change_pct: payload.income_change_pct || '0',
        one_time_expense: payload.one_time_expense || '0',
        extra_monthly_savings: payload.extra_monthly_savings || '0',
        horizon_months: Number(payload.horizon_months) || 6,
      })
      setResult(data)
    } finally {
      setRunning(false)
    }
  }

  const applyPreset = (p) => {
    const next = {
      ...form,
      label: p.label,
      scenario_type: p.scenario_type,
      monthly_expense_delta: p.monthly_expense_delta || '0',
      extra_monthly_savings: p.extra_monthly_savings || '0',
      one_time_expense: p.one_time_expense || '0',
      income_change_pct: p.income_change_pct || '0',
      cancelled_subscription_ids: [],
    }
    setForm(next)
    runSim(next)
  }

  const toggleSub = (id) => {
    setForm((prev) => ({
      ...prev,
      cancelled_subscription_ids: prev.cancelled_subscription_ids.includes(id)
        ? prev.cancelled_subscription_ids.filter((x) => x !== id)
        : [...prev.cancelled_subscription_ids, id],
    }))
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="What-If Financial Simulator"
        subtitle="Explore hypothetical financial choices safely before making real commitments."
        actions={<Badge variant="amber">HYPOTHETICAL ONLY</Badge>}
      />

      <AlertBanner type="warning">
        Simulations are strictly hypothetical and <strong>never modify</strong> your actual balance, transactions, or subscriptions.
      </AlertBanner>

      {/* Preset scenarios */}
      <div className="flex flex-wrap gap-2">
        {PRESETS.map((p) => (
          <button key={p.label} onClick={() => applyPreset(p)} className="btn-secondary text-xs py-2 px-3.5">
            <FlaskConical className="h-3.5 w-3.5 text-blue-600" /> {p.label}
          </button>
        ))}
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-5 card p-6 space-y-4">
          <h2 className="text-base font-bold">Configure Scenario</h2>
          <div>
            <label className="label">Scenario Label</label>
            <input className="input" value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">One-time Purchase (₹)</label>
              <input type="number" min="0" className="input" value={form.one_time_expense} onChange={(e) => setForm({ ...form, one_time_expense: e.target.value })} />
            </div>
            <div>
              <label className="label">Horizon (Months)</label>
              <input type="number" min="1" max="36" className="input" value={form.horizon_months} onChange={(e) => setForm({ ...form, horizon_months: e.target.value })} />
            </div>
            <div>
              <label className="label">Expense Change (₹/mo)</label>
              <input type="number" className="input" placeholder="-1000 to cut" value={form.monthly_expense_delta} onChange={(e) => setForm({ ...form, monthly_expense_delta: e.target.value })} />
            </div>
            <div>
              <label className="label">Income Change (%)</label>
              <input type="number" className="input" placeholder="e.g. 10" value={form.income_change_pct} onChange={(e) => setForm({ ...form, income_change_pct: e.target.value })} />
            </div>
            <div className="col-span-2">
              <label className="label">Extra Monthly Savings Cut (₹/mo)</label>
              <input type="number" min="0" className="input" value={form.extra_monthly_savings} onChange={(e) => setForm({ ...form, extra_monthly_savings: e.target.value })} />
            </div>
          </div>

          {subs.length > 0 && (
            <div>
              <label className="label">What if I cancel these subscriptions?</label>
              <div className="space-y-1.5 max-h-36 overflow-y-auto">
                {subs.map((s) => (
                  <label key={s.id} className="flex items-center justify-between text-xs rounded-lg border border-slate-200 dark:border-slate-700 px-3 py-2 cursor-pointer">
                    <span className="flex items-center gap-2">
                      <input type="checkbox" checked={form.cancelled_subscription_ids.includes(s.id)} onChange={() => toggleSub(s.id)} />
                      {s.name}
                    </span>
                    <span className="font-semibold">{formatINR(s.monthly_equivalent)}/mo</span>
                  </label>
                ))}
              </div>
            </div>
          )}

          <button onClick={() => runSim()} disabled={running} className="btn-primary w-full">
            <Play className="h-4 w-4" /> {running ? 'Simulating...' : 'Run Simulation'}
          </button>
        </div>

        <div className="lg:col-span-7 card p-6">
          {!result ? (
            <div className="h-full flex flex-col items-center justify-center text-center py-16 text-slate-400">
              <FlaskConical className="h-10 w-10 mb-3 opacity-40" />
              <p className="text-sm font-medium">Select a preset or click “Run Simulation” to compare your projected trajectory.</p>
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold">{result.label}</h2>
                <Badge variant="amber">Hypothetical</Badge>
              </div>
              <div className="grid sm:grid-cols-3 gap-3">
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4">
                  <p className="text-[11px] uppercase font-semibold text-slate-400">Monthly Savings Diff</p>
                  <p className={`text-xl font-bold mt-1 ${result.difference.monthly_savings_diff >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
                    {formatINR(result.difference.monthly_savings_diff, { showSign: true })}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4">
                  <p className="text-[11px] uppercase font-semibold text-slate-400">{result.horizon_months}M Balance Diff</p>
                  <p className={`text-xl font-bold mt-1 ${result.difference.projected_balance_diff >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
                    {formatINR(result.difference.projected_balance_diff, { showSign: true })}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-4">
                  <p className="text-[11px] uppercase font-semibold text-slate-400">Est. Health Score Δ</p>
                  <p className={`text-xl font-bold mt-1 ${result.difference.estimated_health_score_delta >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
                    {result.difference.estimated_health_score_delta >= 0 ? '+' : ''}{result.difference.estimated_health_score_delta} pts
                  </p>
                </div>
              </div>

              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={result.projections}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${v >= 1000 || v <= -1000 ? `${(v / 1000).toFixed(0)}k` : v}`} />
                    <Tooltip formatter={(val) => formatINR(val)} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line type="monotone" dataKey="baseline_balance" name="Current Baseline" stroke="#64748b" strokeDasharray="5 5" strokeWidth={2} />
                    <Line type="monotone" dataKey="simulated_balance" name="Simulated Scenario" stroke="#10b981" strokeWidth={2.5} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <p className="text-[11px] text-slate-400">{result.disclaimer}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
