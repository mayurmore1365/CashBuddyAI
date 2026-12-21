import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, CheckCircle2, Sparkles } from 'lucide-react'
import Logo from '../components/Logo'
import { AlertBanner } from '../components/UI'
import { useAuth } from '../context/AuthContext'
import api from '../services/api'
import { extractErrorMessage } from '../utils/format'

const COMMITMENT_FIELDS = [
  { key: 'rent', label: 'Rent (₹/mo)' },
  { key: 'electricity', label: 'Electricity Bill (₹/mo)' },
  { key: 'internet', label: 'Internet / Wi-Fi (₹/mo)' },
  { key: 'mobile', label: 'Mobile Recharge / Postpaid (₹/mo)' },
  { key: 'education', label: 'Education Fees (₹/mo)' },
  { key: 'emi', label: 'Loan EMI (₹/mo)' },
  { key: 'insurance', label: 'Insurance (₹/mo)' },
  { key: 'other', label: 'Other Regular Expenses (₹/mo)' },
]

export default function OnboardingPage() {
  const navigate = useNavigate()
  const { setUser } = useAuth()
  const [step, setStep] = useState(1)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [welcomeMsg, setWelcomeMsg] = useState(() => {
    const val = sessionStorage.getItem('cb_registration_success')
    if (val) {
      sessionStorage.removeItem('cb_registration_success')
      return 'Account created successfully! Welcome to CashBuddy AI.'
    }
    return ''
  })
  const [form, setForm] = useState({
    current_balance: '',
    monthly_income: '',
    income_source: 'Salary',
    income_frequency: 'monthly',
    expected_income_day: '1',
    monthly_savings_target: '',
    emergency_fund_target: '',
    currency: 'INR',
    occupation: '',
  })
  const [commitments, setCommitments] = useState({})

  const handleSubmit = async (skipOptional = false) => {
    setError('')
    setLoading(true)
    try {
      const cleanCommitments = {}
      if (!skipOptional) {
        Object.entries(commitments).forEach(([k, v]) => {
          const num = parseFloat(v)
          if (!Number.isNaN(num) && num > 0) cleanCommitments[k] = num.toFixed(2)
        })
      }
      const { data } = await api.post('/users/onboarding', {
        current_balance: form.current_balance || '0',
        monthly_income: form.monthly_income || '0',
        income_source: form.income_source,
        income_frequency: form.income_frequency,
        expected_income_day: Number(form.expected_income_day) || 1,
        monthly_savings_target: form.monthly_savings_target || '0',
        emergency_fund_target: form.emergency_fund_target || '0',
        currency: form.currency || 'INR',
        occupation: form.occupation || null,
        commitments: cleanCommitments,
      })
      setUser(data)
      navigate('/dashboard')
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-slate-950 py-10 px-4 flex flex-col items-center">
      <div className="mb-6"><Logo /></div>
      <div className="card w-full max-w-2xl p-6 sm:p-8 shadow-md">
        <div className="flex items-center justify-between mb-6">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-blue-600 flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5" /> Step {step} of 2
            </p>
            <h1 className="text-2xl font-bold mt-1">
              {step === 1 ? 'Personalize your financial baseline' : 'Monthly commitments (optional)'}
            </h1>
            <p className="text-sm text-slate-500 mt-1">
              {step === 1
                ? 'This initializes your Safe-to-Spend limit, forecasts, and savings tracking.'
                : 'Add recurring bills so CashBuddy can reserve them accurately in cash-flow predictions.'}
            </p>
          </div>
          <button
            type="button"
            onClick={() => handleSubmit(true)}
            className="text-xs font-semibold text-slate-500 hover:text-slate-900 dark:hover:text-white whitespace-nowrap"
          >
            Skip for now
          </button>
        </div>

        <div className="w-full h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 mb-6 overflow-hidden">
          <div className="h-full bg-emerald-500 transition-all duration-300" style={{ width: step === 1 ? '50%' : '100%' }} />
        </div>

        {welcomeMsg && (
          <div className="mb-4">
            <AlertBanner type="success" onClose={() => setWelcomeMsg('')}>{welcomeMsg}</AlertBanner>
          </div>
        )}
        {error && <div className="mb-4"><AlertBanner type="error">{error}</AlertBanner></div>}

        {step === 1 ? (
          <div className="grid sm:grid-cols-2 gap-4">
            <div>
              <label className="label">Current Available Balance (₹)</label>
              <input type="number" step="0.01" min="0" className="input" placeholder="e.g. 50000" value={form.current_balance} onChange={(e) => setForm({ ...form, current_balance: e.target.value })} />
            </div>
            <div>
              <label className="label">Monthly Income (₹)</label>
              <input type="number" step="0.01" min="0" className="input" placeholder="e.g. 65000" value={form.monthly_income} onChange={(e) => setForm({ ...form, monthly_income: e.target.value })} />
            </div>
            <div>
              <label className="label">Primary Income Source</label>
              <select className="input" value={form.income_source} onChange={(e) => setForm({ ...form, income_source: e.target.value })}>
                <option>Salary</option>
                <option>Freelance</option>
                <option>Business</option>
                <option>Allowance / Stipend</option>
                <option>Investments</option>
                <option>Other</option>
              </select>
            </div>
            <div>
              <label className="label">Income Frequency</label>
              <select className="input" value={form.income_frequency} onChange={(e) => setForm({ ...form, income_frequency: e.target.value })}>
                <option value="monthly">Monthly</option>
                <option value="biweekly">Bi-weekly</option>
                <option value="weekly">Weekly</option>
                <option value="irregular">Irregular</option>
              </select>
            </div>
            <div>
              <label className="label">Expected Income Day (1–31)</label>
              <input type="number" min="1" max="31" className="input" value={form.expected_income_day} onChange={(e) => setForm({ ...form, expected_income_day: e.target.value })} />
            </div>
            <div>
              <label className="label">Monthly Savings Target (₹)</label>
              <input type="number" step="0.01" min="0" className="input" placeholder="e.g. 15000" value={form.monthly_savings_target} onChange={(e) => setForm({ ...form, monthly_savings_target: e.target.value })} />
            </div>
            <div>
              <label className="label">Emergency Fund Target (₹)</label>
              <input type="number" step="0.01" min="0" className="input" placeholder="e.g. 150000" value={form.emergency_fund_target} onChange={(e) => setForm({ ...form, emergency_fund_target: e.target.value })} />
            </div>
            <div>
              <label className="label">Role / Occupation</label>
              <input className="input" placeholder="Student, Software Engineer, etc." value={form.occupation} onChange={(e) => setForm({ ...form, occupation: e.target.value })} />
            </div>
          </div>
        ) : (
          <div className="grid sm:grid-cols-2 gap-4">
            {COMMITMENT_FIELDS.map((c) => (
              <div key={c.key}>
                <label className="label">{c.label}</label>
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  className="input"
                  placeholder="0"
                  value={commitments[c.key] || ''}
                  onChange={(e) => setCommitments({ ...commitments, [c.key]: e.target.value })}
                />
              </div>
            ))}
          </div>
        )}

        <div className="flex items-center justify-between gap-3 mt-8 pt-5 border-t border-slate-100 dark:border-slate-800">
          {step === 2 ? (
            <button type="button" onClick={() => setStep(1)} className="btn-secondary">
              <ArrowLeft className="h-4 w-4" /> Back
            </button>
          ) : (
            <div />
          )}

          {step === 1 ? (
            <button type="button" onClick={() => setStep(2)} className="btn-primary">
              Next: Commitments <ArrowRight className="h-4 w-4" />
            </button>
          ) : (
            <button type="button" onClick={() => handleSubmit(false)} disabled={loading} className="btn-emerald">
              <CheckCircle2 className="h-4 w-4" />
              {loading ? 'Saving setup...' : 'Launch My Dashboard'}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
