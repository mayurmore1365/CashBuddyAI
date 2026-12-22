import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  ArrowLeftRight,
  Calendar,
  ChevronLeft,
  ChevronRight,
  Edit3,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react'
import { AlertBanner, Badge, EmptyState, Modal, PageHeader, Spinner } from '../components/UI'
import { usePeriod } from '../context/PeriodContext'
import api from '../services/api'
import { extractErrorMessage, formatDate, formatINR, todayISO } from '../utils/format'

export default function TransactionsPage() {
  const [params] = useSearchParams()
  const { monthOptions, selectedPeriod, setSelectedPeriod, selectedOption: selectedOpt } = usePeriod()
  const [data, setData] = useState({ items: [], total: 0, page: 1, total_pages: 1 })
  const [categories, setCategories] = useState([])
  const [mlStatus, setMlStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [filters, setFilters] = useState({
    search: params.get('search') || '',
    category_id: '',
    transaction_type: '',
    needs_review: params.get('needs_review') === 'true' ? 'true' : '',
    sort_by: 'transaction_date',
    sort_order: 'desc',
    page: 1,
  })
  const [modalOpen, setModalOpen] = useState(false)
  const [catModalOpen, setCatModalOpen] = useState(false)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState({
    title: '', amount: '', transaction_type: 'expense', category_id: '',
    transaction_date: todayISO(), payment_method: 'UPI', merchant: '',
    description: '', notes: '', create_rule_from_override: false,
  })
  const [newCat, setNewCat] = useState({ name: '', type: 'expense', color: '#2563eb', is_essential: false })
  const [saving, setSaving] = useState(false)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const q = new URLSearchParams()
      Object.entries(filters).forEach(([k, v]) => {
        if (v !== '' && v !== null && v !== undefined) q.set(k, v)
      })
      q.set('date_from', selectedOpt.dateFrom)
      q.set('date_to', selectedOpt.dateTo)
      q.set('page_size', '15')
      const [txRes, catRes, mlRes] = await Promise.all([
        api.get(`/transactions?${q.toString()}`),
        api.get('/categories'),
        api.get('/categorization/status'),
      ])
      setData(txRes.data)
      setCategories(catRes.data)
      setMlStatus(mlRes.data)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [filters, selectedOpt.dateFrom, selectedOpt.dateTo])

  useEffect(() => { loadData() }, [loadData])

  const openCreate = () => {
    setEditing(null)
    setForm({
      title: '', amount: '', transaction_type: 'expense', category_id: '',
      transaction_date: todayISO(), payment_method: 'UPI', merchant: '',
      description: '', notes: '', create_rule_from_override: false,
    })
    setModalOpen(true)
  }

  const openEdit = (tx) => {
    setEditing(tx)
    setForm({
      title: tx.title,
      amount: tx.amount,
      transaction_type: tx.transaction_type,
      category_id: tx.category_id || '',
      transaction_date: tx.transaction_date,
      payment_method: tx.payment_method || 'UPI',
      merchant: tx.merchant || '',
      description: tx.description || '',
      notes: tx.notes || '',
      create_rule_from_override: false,
    })
    setModalOpen(true)
  }

  const handleSave = async (e) => {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      const payload = { ...form, category_id: form.category_id || null }
      if (editing) {
        await api.put(`/transactions/${editing.id}`, payload)
      } else {
        await api.post('/transactions', payload)
      }
      setModalOpen(false)
      loadData()
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this transaction? Your recorded balance will be adjusted.')) return
    try {
      await api.delete(`/transactions/${id}`)
      loadData()
    } catch (err) {
      setError(extractErrorMessage(err))
    }
  }

  const handleCreateCategory = async (e) => {
    e.preventDefault()
    try {
      await api.post('/categories', newCat)
      setCatModalOpen(false)
      setNewCat({ name: '', type: 'expense', color: '#2563eb', is_essential: false })
      loadData()
    } catch (err) {
      setError(extractErrorMessage(err))
    }
  }

  const filteredCats = categories.filter((c) => c.type === form.transaction_type)

  return (
    <div className="space-y-5">
      <PageHeader
        title={
          <span className="inline-flex flex-wrap items-center gap-3">
            <span>Transactions</span>
            <span className="relative inline-flex items-center">
              <Calendar className="h-3.5 w-3.5 text-slate-400 pointer-events-none absolute left-3" />
              <select
                aria-label="Select month"
                value={selectedPeriod}
                onChange={(e) => {
                  setSelectedPeriod(e.target.value)
                  setFilters((prev) => ({ ...prev, page: 1 }))
                }}
                className="input py-1.5 pl-8 pr-7 text-sm font-semibold w-auto cursor-pointer"
              >
                {monthOptions.map((opt) => (
                  <option key={opt.value} value={opt.value}>{opt.label}</option>
                ))}
              </select>
            </span>
          </span>
        }
        subtitle={`${data.total} transaction(s) in ${selectedOpt.label}`}
        actions={
          <>
            <button onClick={() => setCatModalOpen(true)} className="btn-secondary">
              + Custom Category
            </button>
            <Link to="/imports" className="btn-secondary">
              <Upload className="h-4 w-4" /> Import Statement
            </Link>
            <button onClick={openCreate} className="btn-primary">
              <Plus className="h-4 w-4" /> Add Transaction
            </button>
          </>
        }
      />

      {error && <AlertBanner type="error" onClose={() => setError('')}>{error}</AlertBanner>}

      {mlStatus && (
        <div className="card px-4 py-3 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-600 dark:text-slate-400">
          <span className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-emerald-500" />
            <strong>Categorization Engine:</strong>{' '}
            {mlStatus.ml_models?.expense?.trained
              ? `Active ML model (${mlStatus.ml_models.expense.sample_count} labeled expenses)`
              : `Rule + Keyword active (${mlStatus.ml_models?.expense?.sample_count || 0}/${mlStatus.ml_models?.expense?.min_samples_required || 15} expenses needed for ML training)`}
          </span>
          <Badge variant="blue">{mlStatus.rules_count} custom rule(s)</Badge>
        </div>
      )}

      {/* Filters */}
      <div className="card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        <div className="relative lg:col-span-2">
          <Search className="h-4 w-4 text-slate-400 absolute left-3 top-3" />
          <input
            className="input pl-9"
            placeholder="Search title, merchant, notes..."
            value={filters.search}
            onChange={(e) => setFilters({ ...filters, search: e.target.value, page: 1 })}
          />
        </div>
        <select
          className="input"
          value={filters.transaction_type}
          onChange={(e) => setFilters({ ...filters, transaction_type: e.target.value, page: 1 })}
        >
          <option value="">All Types</option>
          <option value="expense">Expense</option>
          <option value="income">Income</option>
        </select>
        <select
          className="input"
          value={filters.category_id}
          onChange={(e) => setFilters({ ...filters, category_id: e.target.value, page: 1 })}
        >
          <option value="">All Categories</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>{c.name} ({c.type})</option>
          ))}
        </select>
        <select
          className="input"
          value={filters.needs_review}
          onChange={(e) => setFilters({ ...filters, needs_review: e.target.value, page: 1 })}
        >
          <option value="">All Status</option>
          <option value="true">Needs Review</option>
          <option value="false">Verified</option>
        </select>
        <select
          className="input"
          value={`${filters.sort_by}:${filters.sort_order}`}
          onChange={(e) => {
            const [sort_by, sort_order] = e.target.value.split(':')
            setFilters({ ...filters, sort_by, sort_order, page: 1 })
          }}
        >
          <option value="transaction_date:desc">Newest First</option>
          <option value="transaction_date:asc">Oldest First</option>
          <option value="amount:desc">Highest Amount</option>
          <option value="amount:asc">Lowest Amount</option>
        </select>
      </div>

      {/* Table */}
      {loading ? (
        <Spinner />
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={ArrowLeftRight}
          title={`No transactions found for ${selectedOpt.label}`}
          description="Try selecting another month, adjusting your filters, or adding a transaction."
          action={<button onClick={openCreate} className="btn-primary"><Plus className="h-4 w-4" /> Add Transaction</button>}
        />
      ) : (
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs uppercase text-slate-500 border-b border-slate-200 dark:border-slate-800">
                <tr>
                  <th className="px-4 py-3">Date</th>
                  <th className="px-4 py-3">Transaction</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Method</th>
                  <th className="px-4 py-3 text-right">Amount</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {data.items.map((tx) => (
                  <tr key={tx.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition">
                    <td className="px-4 py-3 whitespace-nowrap text-slate-500">{formatDate(tx.transaction_date)}</td>
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-900 dark:text-white">{tx.title}</p>
                      <p className="text-xs text-slate-500 truncate max-w-xs">
                        {tx.merchant || tx.description || tx.source}
                      </p>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <Badge variant={tx.needs_review ? 'amber' : 'slate'}>
                          {tx.category?.name || 'Uncategorized'}
                        </Badge>
                        {tx.needs_review && <span className="text-[10px] font-semibold text-amber-600">Review</span>}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-slate-500 whitespace-nowrap">{tx.payment_method || '—'}</td>
                    <td className={`px-4 py-3 text-right font-bold whitespace-nowrap ${tx.transaction_type === 'income' ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-900 dark:text-white'}`}>
                      {tx.transaction_type === 'income' ? '+' : '-'}{formatINR(tx.amount, { decimals: 2 })}
                    </td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      <button onClick={() => openEdit(tx)} className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800" title="Edit">
                        <Edit3 className="h-4 w-4" />
                      </button>
                      <button onClick={() => handleDelete(tx.id)} className="p-1.5 rounded-lg text-red-500 hover:bg-red-50 dark:hover:bg-red-950/30" title="Delete">
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="flex items-center justify-between px-4 py-3 border-t border-slate-100 dark:border-slate-800 text-xs text-slate-500">
            <span>Page {data.page} of {data.total_pages} ({data.total} items)</span>
            <div className="flex gap-2">
              <button
                disabled={data.page <= 1}
                onClick={() => setFilters({ ...filters, page: filters.page - 1 })}
                className="btn-secondary py-1.5 px-2.5 text-xs"
              >
                <ChevronLeft className="h-3.5 w-3.5" /> Prev
              </button>
              <button
                disabled={data.page >= data.total_pages}
                onClick={() => setFilters({ ...filters, page: filters.page + 1 })}
                className="btn-secondary py-1.5 px-2.5 text-xs"
              >
                Next <ChevronRight className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Add/Edit Transaction Modal */}
      <Modal open={modalOpen} onClose={() => setModalOpen(false)} title={editing ? 'Edit Transaction' : 'Add Transaction'}>
        <form onSubmit={handleSave} className="space-y-4">
          <div className="grid grid-cols-2 gap-2 p-1 rounded-xl bg-slate-100 dark:bg-slate-800">
            {['expense', 'income'].map((t) => (
              <button
                type="button"
                key={t}
                onClick={() => setForm({ ...form, transaction_type: t, category_id: '' })}
                className={`py-2 rounded-lg text-sm font-semibold capitalize transition ${
                  form.transaction_type === t
                    ? t === 'income' ? 'bg-emerald-600 text-white shadow' : 'bg-navy-900 text-white shadow'
                    : 'text-slate-600 dark:text-slate-400'
                }`}
              >
                {t}
              </button>
            ))}
          </div>
          <div className="grid sm:grid-cols-2 gap-3">
            <div>
              <label className="label">Title</label>
              <input className="input" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Swiggy Dinner" />
            </div>
            <div>
              <label className="label">Amount (₹)</label>
              <input type="number" step="0.01" min="0.01" className="input" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="500.00" />
            </div>
            <div>
              <label className="label">Category (blank = auto-detect)</label>
              <select className="input" value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
                <option value="">✨ Auto-categorize</option>
                {filteredCats.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </div>
            <div>
              <label className="label">Date</label>
              <input type="date" className="input" required value={form.transaction_date} onChange={(e) => setForm({ ...form, transaction_date: e.target.value })} />
            </div>
            <div>
              <label className="label">Payment Method</label>
              <select className="input" value={form.payment_method} onChange={(e) => setForm({ ...form, payment_method: e.target.value })}>
                <option>UPI</option><option>Card</option><option>Bank Transfer</option><option>Cash</option><option>AutoPay</option><option>Wallet</option>
              </select>
            </div>
            <div>
              <label className="label">Merchant / Counterparty</label>
              <input className="input" value={form.merchant} onChange={(e) => setForm({ ...form, merchant: e.target.value })} placeholder="Swiggy, Amazon..." />
            </div>
          </div>
          <div>
            <label className="label">Description / Notes</label>
            <textarea className="input" rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} placeholder="Optional context..." />
          </div>
          {form.category_id && (
            <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
              <input type="checkbox" checked={form.create_rule_from_override} onChange={(e) => setForm({ ...form, create_rule_from_override: e.target.checked })} className="rounded" />
              Save a rule to suggest this category for similar future merchants
            </label>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={() => setModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" disabled={saving} className="btn-primary">{saving ? 'Saving...' : 'Save Transaction'}</button>
          </div>
        </form>
      </Modal>

      {/* Create Custom Category Modal */}
      <Modal open={catModalOpen} onClose={() => setCatModalOpen(false)} title="Create Custom Category">
        <form onSubmit={handleCreateCategory} className="space-y-4">
          <div>
            <label className="label">Category Name</label>
            <input className="input" required value={newCat.name} onChange={(e) => setNewCat({ ...newCat, name: e.target.value })} placeholder="Pet Care, Fitness, Side Hustle..." />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="label">Type</label>
              <select className="input" value={newCat.type} onChange={(e) => setNewCat({ ...newCat, type: e.target.value })}>
                <option value="expense">Expense</option>
                <option value="income">Income</option>
              </select>
            </div>
            <div>
              <label className="label">Color</label>
              <input type="color" className="input h-10 p-1" value={newCat.color} onChange={(e) => setNewCat({ ...newCat, color: e.target.value })} />
            </div>
          </div>
          {newCat.type === 'expense' && (
            <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
              <input type="checkbox" checked={newCat.is_essential} onChange={(e) => setNewCat({ ...newCat, is_essential: e.target.checked })} className="rounded" />
              Mark as essential expense (reserved in Safe-to-Spend)
            </label>
          )}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCatModalOpen(false)} className="btn-secondary">Cancel</button>
            <button type="submit" className="btn-primary">Create Category</button>
          </div>
        </form>
      </Modal>
    </div>
  )
}
