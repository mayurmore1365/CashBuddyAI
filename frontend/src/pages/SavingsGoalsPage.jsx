import { useEffect, useState } from 'react'
import { Plus, Target, Trash2 } from 'lucide-react'
import { AlertBanner, Badge, EmptyState, Modal, PageHeader, Spinner } from '../components/UI'
import api from '../services/api'
import { extractErrorMessage, formatDate, formatINR } from '../utils/format'

export default function SavingsGoalsPage() {
  const [goals, setGoals] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [contribGoal, setContribGoal] = useState(null)
  const [contribAmt, setContribAmt] = useState('')
  const [form, setForm] = useState({ name: '', target_amount: '', current_amount: '0', target_date: '', priority: 'medium', description: '' })

  const load = async () => {
    setLoading(true)
    try {
      const { data } = await api.get('/goals')
      setGoals(data)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const handleCreate = async (e) => {
    e.preventDefault()
    try {
      await api.post('/goals', { ...form, target_date: form.target_date || null })
      setCreateOpen(false)
      setForm({ name: '', target_amount: '', current_amount: '0', target_date: '', priority: 'medium', description: '' })
      load()
    } catch (err) {
      setError(extractErrorMessage(err))
    }
  }

  const handleContribute = async (e) => {
    e.preventDefault()
    try {
      await api.put(`/goals/${contribGoal.id}`, { add_contribution: contribAmt })
      setContribGoal(null)
      setContribAmt('')
      load()
    } catch (err) {
      setError(extractErrorMessage(err))
    }
  }

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this savings goal?')) return
    await api.delete(`/goals/${id}`)
    load()
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Savings Goals"
        subtitle="Track milestones clearly without double-counting against bank transactions."
        actions={<button onClick={() => setCreateOpen(true)} className="btn-primary"><Plus className="h-4 w-4" /> New Goal</button>}
      />

      {error && <AlertBanner type="error" onClose={() => setError('')}>{error}</AlertBanner>}

      <AlertBanner type="info">
        Goal contributions are tracked separately from bank ledger transactions to prevent double counting your expenses or balance.
      </AlertBanner>

      {loading ? (
        <Spinner />
      ) : goals.length === 0 ? (
        <EmptyState
          icon={Target}
          title="No savings goals yet"
          description="Set targets for an emergency fund, laptop, travel, or education and monitor your monthly required pace."
          action={<button onClick={() => setCreateOpen(true)} className="btn-primary"><Plus className="h-4 w-4" /> Create First Goal</button>}
        />
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {goals.map((g) => (
            <div key={g.id} className="card p-5 flex flex-col justify-between space-y-4">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="font-bold text-base text-slate-900 dark:text-white">{g.name}</h3>
                    <div className="flex items-center gap-1.5 mt-1">
                      <Badge variant={g.priority === 'high' ? 'red' : g.priority === 'medium' ? 'blue' : 'slate'}>{g.priority}</Badge>
                      {g.is_completed && <Badge variant="green">Achieved</Badge>}
                    </div>
                  </div>
                  <button onClick={() => handleDelete(g.id)} className="p-1 text-slate-400 hover:text-red-500">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
                {g.description && <p className="text-xs text-slate-500 mt-2">{g.description}</p>}

                <div className="mt-4 space-y-1.5">
                  <div className="flex justify-between text-xs font-semibold">
                    <span>{formatINR(g.current_amount)} saved</span>
                    <span className="text-emerald-600">{Number(g.completion_pct).toFixed(0)}%</span>
                  </div>
                  <div className="w-full h-2.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                    <div className="h-full bg-emerald-500 rounded-full transition-all" style={{ width: `${Math.min(100, Number(g.completion_pct))}%` }} />
                  </div>
                  <div className="flex justify-between text-[11px] text-slate-500">
                    <span>Remaining: {formatINR(g.remaining_amount)}</span>
                    <span>Target: {formatINR(g.target_amount)}</span>
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 space-y-1 text-xs text-slate-500">
                  {g.required_monthly_savings && (
                    <p>Required pace: <strong className="text-slate-900 dark:text-white">{formatINR(g.required_monthly_savings)}/mo</strong></p>
                  )}
                  {g.target_date && <p>Target date: {formatDate(g.target_date)}</p>}
                  {g.estimated_completion_date && <p>Estimated completion: {formatDate(g.estimated_completion_date)}</p>}
                </div>
              </div>

              {!g.is_completed && (
                <button onClick={() => setContribGoal(g)} className="btn-emerald w-full py-2 text-xs">
                  + Update Saved Amount
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create Savings Goal">
        <form onSubmit={handleCreate} className="space-y-4">
          <div>
            <label className="label">Goal Name</label>
            <input className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Emergency Fund, Laptop, Travel..." />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Target Amount (₹)</label>
              <input type="number" min="1" step="0.01" className="input" required value={form.target_amount} onChange={(e) => setForm({ ...form, target_amount: e.target.value })} />
            </div>
            <div>
              <label className="label">Already Saved (₹)</label>
              <input type="number" min="0" step="0.01" className="input" value={form.current_amount} onChange={(e) => setForm({ ...form, current_amount: e.target.value })} />
            </div>
            <div>
              <label className="label">Target Date</label>
              <input type="date" className="input" value={form.target_date} onChange={(e) => setForm({ ...form, target_date: e.target.value })} />
            </div>
            <div>
              <label className="label">Priority</label>
              <select className="input" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
          </div>
          <div>
            <label className="label">Description (optional)</label>
            <textarea className="input" rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCreateOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Goal</button>
          </div>
        </form>
      </Modal>

      <Modal open={Boolean(contribGoal)} onClose={() => setContribGoal(null)} title={`Add Progress: ${contribGoal?.name || ''}`}>
        <form onSubmit={handleContribute} className="space-y-4">
          <p className="text-xs text-slate-500">
            Enter an amount to add to this goal tracker (use negative value to adjust downward). This will not alter your bank transaction history.
          </p>
          <div>
            <label className="label">Amount (₹)</label>
            <input type="number" step="0.01" className="input" required value={contribAmt} onChange={(e) => setContribAmt(e.target.value)} placeholder="2500" />
          </div>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setContribGoal(null)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-emerald">Save Progress</button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
