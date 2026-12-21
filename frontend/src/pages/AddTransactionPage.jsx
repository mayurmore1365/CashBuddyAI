import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, CheckCircle2 } from 'lucide-react'
import { AlertBanner, PageHeader } from '../components/UI'
import api from '../services/api'
import { extractErrorMessage, todayISO } from '../utils/format'

export default function AddTransactionPage() {
  const navigate = useNavigate()
  const [categories, setCategories] = useState([])
  const [form, setForm] = useState({
    title: '', amount: '', transaction_type: 'expense', category_id: '',
    transaction_date: todayISO(), payment_method: 'UPI', merchant: '',
    description: '', notes: '', create_rule_from_override: false,
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    api.get('/categories').then((r) => setCategories(r.data)).catch(() => {})
  }, [])

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSaving(true)
    try {
      await api.post('/transactions', {
        ...form,
        category_id: form.category_id || null,
      })
      navigate('/transactions')
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const opts = categories.filter((c) => c.type === form.transaction_type)

  return (
    <div className="max-w-2xl mx-auto">
      <PageHeader
        title="Add Transaction"
        subtitle="Record income or expenses with decimal-safe precision and automatic categorization."
        actions={<button onClick={() => navigate(-1)} className="btn-secondary"><ArrowLeft className="h-4 w-4" /> Back</button>}
      />
      <div className="card p-6 sm:p-8">
        <form onSubmit={handleSubmit} className="space-y-5">
          {error && <AlertBanner type="error">{error}</AlertBanner>}

          <div className="grid grid-cols-2 gap-2 p-1 rounded-xl bg-slate-100 dark:bg-slate-800">
            {['expense', 'income'].map((t) => (
              <button
                type="button"
                key={t}
                onClick={() => setForm({ ...form, transaction_type: t, category_id: '' })}
                className={`py-2.5 rounded-lg text-sm font-semibold capitalize transition ${
                  form.transaction_type === t
                    ? t === 'income' ? 'bg-emerald-600 text-white shadow' : 'bg-navy-900 text-white shadow'
                    : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                {t}
              </button>
            ))}
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="label">Transaction Title</label>
              <input className="input" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="e.g. Blinkit Groceries" />
            </div>
            <div>
              <label className="label">Amount (₹)</label>
              <input type="number" step="0.01" min="0.01" className="input" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="0.00" />
            </div>
            <div>
              <label className="label">Category</label>
              <select className="input" value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
                <option value="">✨ Auto-categorize with AI engine</option>
                {opts.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Date</label>
              <input type="date" className="input" required value={form.transaction_date} onChange={(e) => setForm({ ...form, transaction_date: e.target.value })} />
            </div>
            <div>
              <label className="label">Payment Method</label>
              <select className="input" value={form.payment_method} onChange={(e) => setForm({ ...form, payment_method: e.target.value })}>
                <option>UPI</option><option>Debit Card</option><option>Credit Card</option><option>Bank Transfer</option><option>Cash</option><option>AutoPay</option><option>Wallet</option>
              </select>
            </div>
            <div>
              <label className="label">Merchant / Counterparty</label>
              <input className="input" value={form.merchant} onChange={(e) => setForm({ ...form, merchant: e.target.value })} placeholder="e.g. Blinkit, Employer" />
            </div>
          </div>
          <div>
            <label className="label">Description</label>
            <input className="input" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="Optional bank narration or details" />
          </div>
          <div>
            <label className="label">Notes</label>
            <textarea className="input" rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} placeholder="Personal notes..." />
          </div>
          <div className="flex justify-end gap-3 pt-2">
            <button type="button" onClick={() => navigate('/transactions')} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={saving} className="btn-emerald">
              <CheckCircle2 className="h-4 w-4" /> {saving ? 'Saving...' : 'Save Transaction'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
