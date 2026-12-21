import { useEffect, useState } from 'react'
import { Check, Plus, Repeat, Search, SkipForward, Trash2, X } from 'lucide-react'
import { AlertBanner, Badge, EmptyState, MetricCard, Modal, PageHeader, Spinner } from '../components/UI'
import api from '../services/api'
import { extractErrorMessage, formatDate, formatINR, todayISO } from '../utils/format'

export default function SubscriptionsPage() {
  const [subs, setSubs] = useState({ items: [], summary: { active_count: 0, cancelled_count: 0, monthly_cost: 0, annual_cost: 0 } })
  const [scheduled, setScheduled] = useState([])
  const [candidates, setCandidates] = useState([])
  const [categories, setCategories] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [modalOpen, setModalOpen] = useState(false)
  const [form, setForm] = useState({
    name: '', amount: '', frequency: 'monthly', next_due_date: todayISO(),
    category_id: '', payment_method: 'UPI AutoPay', is_essential: false, notes: '',
  })

  const load = async () => {
    setLoading(true)
    try {
      const [s, sp, cat] = await Promise.all([
        api.get('/subscriptions'),
        api.get('/scheduled-payments'),
        api.get('/categories?type=expense'),
      ])
      setSubs(s.data)
      setScheduled(sp.data)
      setCategories(cat.data)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const runDetect = async () => {
    try {
      const { data } = await api.get('/subscriptions/detect')
      setCandidates(data.candidates || [])
      if (!data.candidates?.length) {
        setError('No new recurring payment patterns detected yet from your transaction history.')
      }
    } catch (err) {
      setError(extractErrorMessage(err))
    }
  }

  const addCandidate = async (c) => {
    await api.post('/subscriptions', {
      name: c.name,
      merchant: c.merchant,
      amount: c.amount,
      frequency: c.frequency,
      next_due_date: c.suggested_next_due_date,
      category_id: c.category_id || null,
    })
    setCandidates((prev) => prev.filter((x) => x.name !== c.name))
    load()
  }

  const handleCreate = async (e) => {
    e.preventDefault()
    try {
      await api.post('/subscriptions', { ...form, category_id: form.category_id || null })
      setModalOpen(false)
      setForm({ name: '', amount: '', frequency: 'monthly', next_due_date: todayISO(), category_id: '', payment_method: 'UPI AutoPay', is_essential: false, notes: '' })
      load()
    } catch (err) {
      setError(extractErrorMessage(err))
    }
  }

  const handleToggleCancel = async (s) => {
    await api.put(`/subscriptions/${s.id}`, { status: s.status === 'active' ? 'cancelled' : 'active' })
    load()
  }

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this subscription?')) return
    await api.delete(`/subscriptions/${id}`)
    load()
  }

  const actScheduled = async (id, action) => {
    try {
      await api.post(`/scheduled-payments/${id}/action`, { action, record_transaction: action === 'confirm' })
      load()
    } catch (err) {
      setError(extractErrorMessage(err))
    }
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Recurring Payments & Subscriptions"
        subtitle="Scheduled payments remain separate from confirmed transactions until you confirm or match an import."
        actions={
          <>
            <button onClick={runDetect} className="btn-secondary"><Search className="h-4 w-4" /> Auto-Detect</button>
            <button onClick={() => setModalOpen(true)} className="btn-primary"><Plus className="h-4 w-4" /> Add Subscription</button>
          </>
        }
      />

      {error && <AlertBanner type="info" onClose={() => setError('')}>{error}</AlertBanner>}

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard label="Active Subscriptions" value={subs.summary.active_count} icon={Repeat} />
        <MetricCard label="Monthly Cost" value={formatINR(subs.summary.monthly_cost)} icon={Repeat} />
        <MetricCard label="Annual Cost" value={formatINR(subs.summary.annual_cost)} icon={Repeat} />
        <MetricCard label="Cancelled" value={subs.summary.cancelled_count} icon={X} />
      </div>

      {candidates.length > 0 && (
        <div className="card p-5 border-emerald-200 dark:border-emerald-900">
          <h3 className="text-sm font-bold mb-3">Detected Recurring Candidates</h3>
          <div className="space-y-2">
            {candidates.map((c) => (
              <div key={c.name} className="flex flex-wrap items-center justify-between gap-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 px-4 py-3 text-sm">
                <div>
                  <span className="font-semibold">{c.name}</span> · {formatINR(c.amount)} ({c.frequency}) · {c.occurrences} occurrences
                </div>
                <button onClick={() => addCandidate(c)} className="btn-emerald py-1.5 px-3 text-xs">+ Track Subscription</button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Scheduled Payments */}
      {scheduled.filter((sp) => sp.status === 'scheduled').length > 0 && (
        <div className="card overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold">Upcoming Scheduled Payments</h2>
              <p className="text-xs text-slate-500">Not counted as actual bank transactions until confirmed or matched.</p>
            </div>
            <Badge variant="amber">Scheduled</Badge>
          </div>
          <div className="divide-y divide-slate-100 dark:divide-slate-800">
            {scheduled.filter((sp) => sp.status === 'scheduled').map((sp) => (
              <div key={sp.id} className="px-5 py-3.5 flex flex-wrap items-center justify-between gap-3 text-sm">
                <div>
                  <p className="font-semibold">{sp.title}</p>
                  <p className="text-xs text-slate-500">Due {formatDate(sp.due_date)} · {sp.is_essential ? 'Essential' : 'Optional'}</p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="font-bold mr-2">{formatINR(sp.amount)}</span>
                  <button onClick={() => actScheduled(sp.id, 'confirm')} className="btn-emerald py-1 px-2.5 text-xs"><Check className="h-3.5 w-3.5" /> Confirm</button>
                  <button onClick={() => actScheduled(sp.id, 'skip')} className="btn-secondary py-1 px-2.5 text-xs"><SkipForward className="h-3.5 w-3.5" /> Skip</button>
                  <button onClick={() => actScheduled(sp.id, 'cancel')} className="btn-secondary py-1 px-2.5 text-xs text-red-600"><X className="h-3.5 w-3.5" /></button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Subscriptions list */}
      {loading ? (
        <Spinner />
      ) : subs.items.length === 0 ? (
        <EmptyState
          icon={Repeat}
          title="No subscriptions tracked yet"
          description="Add recurring bills like rent, broadband, Netflix, or EMIs—or click Auto-Detect to scan past transactions."
          action={<button onClick={() => setModalOpen(true)} className="btn-primary"><Plus className="h-4 w-4" /> Add Subscription</button>}
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Name</th>
                  <th className="px-4 py-3">Frequency</th>
                  <th className="px-4 py-3">Next Due</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Amount</th>
                  <th className="px-4 py-3 text-right">Monthly Eq.</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {subs.items.map((s) => (
                  <tr key={s.id} className={s.status === 'cancelled' ? 'opacity-60' : ''}>
                    <td className="px-4 py-3 font-semibold">{s.name} {s.is_essential && <Badge variant="blue">Essential</Badge>}</td>
                    <td className="px-4 py-3 capitalize text-slate-500">{s.frequency}</td>
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">{formatDate(s.next_due_date)}</td>
                    <td className="px-4 py-3"><Badge variant={s.status === 'active' ? 'green' : 'slate'}>{s.status}</Badge></td>
                    <td className="px-4 py-3 text-right font-semibold">{formatINR(s.amount)}</td>
                    <td className="px-4 py-3 text-right text-slate-500">{formatINR(s.monthly_equivalent)}</td>
                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-1">
                      <button onClick={() => handleToggleCancel(s)} className="text-xs font-semibold text-blue-600 hover:underline">
                        {s.status === 'active' ? 'Cancel' : 'Reactivate'}
                      </button>
                      <button onClick={() => handleDelete(s.id)} className="p-1 text-red-500 hover:bg-red-50 rounded-lg inline-flex">
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title="Add Subscription / Recurring Bill">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="label">Name</label>
              <input className="input" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Netflix, Rent, ACT Fibernet..." />
            </div>
            <div>
              <label className="label">Amount (₹)</label>
              <input type="number" step="0.01" min="1" className="input" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} />
            </div>
            <div>
              <label className="label">Frequency</label>
              <select className="input" value={form.frequency} onChange={(e) => setForm({ ...form, frequency: e.target.value })}>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
                <option value="quarterly">Quarterly</option>
                <option value="yearly">Yearly</option>
              </select>
            </div>
            <div>
              <label className="label">Next Due Date</label>
              <input type="date" className="input" required value={form.next_due_date} onChange={(e) => setForm({ ...form, next_due_date: e.target.value })} />
            </div>
            <div>
              <label className="label">Category</label>
              <select className="input" value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
                <option value="">Select...</option>
                {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Payment Method</label>
              <input className="input" value={form.payment_method} onChange={(e) => setForm({ ...form, payment_method: e.target.value })} />
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
            <input type="checkbox" checked={form.is_essential} onChange={(e) => setForm({ ...form, is_essential: e.target.checked })} className="rounded" />
            Mark as essential commitment
          </label>
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Save Subscription</button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
