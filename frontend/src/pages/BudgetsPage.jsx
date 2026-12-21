import { useEffect, useState } from 'react'
import { PieChart as PieIcon, Plus, Trash2 } from 'lucide-react'
import { AlertBanner, Badge, EmptyState, Modal, PageHeader, Spinner } from '../components/UI'
import api from '../services/api'
import { extractErrorMessage, formatINR } from '../utils/format'

export default function BudgetsPage() {
  const now = new Date()
  const [month, setMonth] = useState(now.getMonth() + 1)
  const [year, setYear] = useState(now.getFullYear())
  const [budgets, setBudgets] = useState([])
  const [categories, setCategories] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [form, setForm] = useState({
    category_id: '', amount: '', alert_threshold_warning: 70, alert_threshold_critical: 90, is_essential: false,
  })

  const load = async () => {
    setLoading(true)
    try {
      const [b, c] = await Promise.all([
        api.get(`/budgets?month=${month}&year=${year}`),
        api.get('/categories?type=expense'),
      ])
      setBudgets(b.data)
      setCategories(c.data)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [month, year])

  const handleSave = async (e) => {
    e.preventDefault()
    setError('')
    try {
      await api.post('/budgets', {
        ...form,
        month,
        year,
        alert_threshold_warning: Number(form.alert_threshold_warning),
        alert_threshold_critical: Number(form.alert_threshold_critical),
      })
      setModalOpen(false)
      setForm({ category_id: '', amount: '', alert_threshold_warning: 70, alert_threshold_critical: 90, is_essential: false })
      load()
    } catch (err) {
      setError(extractErrorMessage(err))
    }
  }

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this budget?')) return
    await api.delete(`/budgets/${id}`)
    load()
  }

  const totalBudget = budgets.reduce((s, b) => s + Number(b.amount), 0)
  const totalSpent = budgets.reduce((s, b) => s + Number(b.spent), 0)

  return (
    <div className="space-y-6">
      <PageHeader
        title="Budget Planner"
        subtitle="Set monthly spending limits with automated 70%, 90%, and 100% alert thresholds."
        actions={
          <>
            <select className="input py-2 w-32" value={month} onChange={(e) => setMonth(Number(e.target.value))}>
              {Array.from({ length: 12 }, (_, i) => (
                <option key={i + 1} value={i + 1}>
                  {new Date(2025, i, 1).toLocaleString('en-IN', { month: 'long' })}
                </option>
              ))}
            </select>
            <button onClick={() => setModalOpen(true)} className="btn-primary">
              <Plus className="h-4 w-4" /> Set Budget
            </button>
          </>
        }
      />

      {error && <AlertBanner type="error" onClose={() => setError('')}>{error}</AlertBanner>}

      {budgets.length > 0 && (
        <div className="card p-5 grid sm:grid-cols-3 gap-4">
          <div>
            <p className="text-xs font-semibold uppercase text-slate-400">Total Monthly Budget</p>
            <p className="text-2xl font-bold mt-1">{formatINR(totalBudget)}</p>
          </div>
          <div>
            <p className="text-xs font-semibold uppercase text-slate-400">Total Spent</p>
            <p className="text-2xl font-bold mt-1 text-blue-600">{formatINR(totalSpent)}</p>
          </div>
          <div>
            <p className="text-xs font-semibold uppercase text-slate-400">Remaining</p>
            <p className={`text-2xl font-bold mt-1 ${totalBudget - totalSpent >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
              {formatINR(totalBudget - totalSpent)}
            </p>
          </div>
        </div>
      )}

      {loading ? (
        <Spinner />
      ) : budgets.length === 0 ? (
        <EmptyState
          icon={PieIcon}
          title="No budgets set for this month"
          description="Create category budgets for Food, Groceries, Shopping, or Travel to stay on track and unlock budget discipline scoring."
          action={<button onClick={() => setModalOpen(true)} className="btn-primary"><Plus className="h-4 w-4" /> Create First Budget</button>}
        />
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {budgets.map((b) => {
            const pct = Math.min(100, Number(b.utilization_pct))
            const barColor =
              b.status === 'exceeded' ? 'bg-red-500' : b.status === 'critical' ? 'bg-orange-500' : b.status === 'warning' ? 'bg-amber-500' : 'bg-emerald-500'
            const badgeVar =
              b.status === 'exceeded' ? 'red' : b.status === 'critical' || b.status === 'warning' ? 'amber' : 'green'
            return (
              <div key={b.id} className="card p-5 space-y-3">
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="font-bold text-slate-900 dark:text-white flex items-center gap-2">
                      {b.category.name}
                      {b.is_essential && <Badge variant="blue">Essential</Badge>}
                    </h3>
                    <p className="text-xs text-slate-500 mt-0.5">{Number(b.utilization_pct).toFixed(0)}% used</p>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Badge variant={badgeVar}>{b.status.replace('_', ' ')}</Badge>
                    <button onClick={() => handleDelete(b.id)} className="p-1 text-slate-400 hover:text-red-500">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
                <div className="w-full h-2.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                  <div className={`h-full rounded-full transition-all ${barColor}`} style={{ width: `${pct}%` }} />
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-slate-500">Spent: <strong className="text-slate-900 dark:text-white">{formatINR(b.spent)}</strong></span>
                  <span className="text-slate-500">Limit: <strong>{formatINR(b.amount)}</strong></span>
                </div>
                <p className={`text-xs font-semibold ${Number(b.remaining) >= 0 ? 'text-emerald-600' : 'text-red-600'}`}>
                  {Number(b.remaining) >= 0 ? `${formatINR(b.remaining)} remaining` : `Exceeded by ${formatINR(Math.abs(b.remaining))}`}
                </p>
              </div>
            )
          })}
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Set Monthly Category Budget">
        <form onSubmit={handleSave} className="space-y-4">
          <div>
            <label className="label">Expense Category</label>
            <select className="input" required value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
              <option value="">Select category...</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          <div>
            <label className="label">Monthly Limit (₹)</label>
            <input type="number" min="1" step="0.01" className="input" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="5000" />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Warning Alert (%)</label>
              <input type="number" min="10" max="95" className="input" value={form.alert_threshold_warning} onChange={(e) => setForm({ ...form, alert_threshold_warning: e.target.value })} />
            </div>
            <div>
              <label className="label">Critical Alert (%)</label>
              <input type="number" min="20" max="100" className="input" value={form.alert_threshold_critical} onChange={(e) => setForm({ ...form, alert_threshold_critical: e.target.value })} />
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
            <input type="checkbox" checked={form.is_essential} onChange={(e) => setForm({ ...form, is_essential: e.target.checked })} className="rounded" />
            Essential budget (remaining amount reserved in Safe-to-Spend)
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Budget</button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
