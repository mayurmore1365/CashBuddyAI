import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  CheckCircle2,
  Download,
  FileSpreadsheet,
  KeyRound,
  Link2,
  LogOut,
  Monitor,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  Upload,
} from 'lucide-react'
import { AlertBanner, Badge, PageHeader } from '../components/UI'
import { useAuth } from '../context/AuthContext'
import { useTheme } from '../context/ThemeContext'
import api from '../services/api'
import { extractErrorMessage, formatDate } from '../utils/format'

export function SettingsPage() {
  const { user, setUser } = useAuth()
  const { theme, setTheme } = useTheme()
  const [profile, setProfile] = useState({
    full_name: user?.full_name || '',
    phone_number: user?.profile?.phone_number || '',
    occupation: user?.profile?.occupation || '',
    currency: user?.profile?.currency || 'INR',
    current_balance: user?.profile?.current_balance || '0',
    monthly_income: user?.profile?.monthly_income || '0',
    monthly_savings_target: user?.profile?.monthly_savings_target || '0',
    emergency_fund_target: user?.profile?.emergency_fund_target || '0',
    expected_income_day: user?.profile?.expected_income_day || 1,
  })
  const [prefs, setPrefs] = useState({
    budget_alerts: true,
    subscription_reminders: true,
    low_balance_alerts: true,
    low_balance_threshold: '2000',
    ai_insights_enabled: true,
  })
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  useEffect(() => {
    api.get('/users/preferences').then((r) => setPrefs((p) => ({ ...p, ...r.data }))).catch(() => {})
  }, [])

  const saveProfile = async (e) => {
    e.preventDefault()
    setMsg('')
    setErr('')
    try {
      const { data } = await api.put('/users/profile', profile)
      setUser(data)
      setMsg('Profile and financial preferences updated.')
    } catch (error) {
      setErr(extractErrorMessage(error))
    }
  }

  const savePrefs = async (e) => {
    e.preventDefault()
    setMsg('')
    setErr('')
    try {
      await api.put('/users/preferences', { ...prefs, theme })
      setMsg('Notification & appearance preferences saved.')
    } catch (error) {
      setErr(extractErrorMessage(error))
    }
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <PageHeader title="Settings & Profile" subtitle="Manage your personal information, financial baseline, notifications, and appearance." />

      {msg && <AlertBanner type="success" onClose={() => setMsg('')}>{msg}</AlertBanner>}
      {err && <AlertBanner type="error" onClose={() => setErr('')}>{err}</AlertBanner>}

      <form onSubmit={saveProfile} className="card p-6 space-y-4">
        <h2 className="text-base font-bold">Profile & Financial Baseline</h2>
        <div className="grid sm:grid-cols-2 gap-4">
          <div>
            <label className="label">Full Name</label>
            <input className="input" value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
          </div>
          <div>
            <label className="label">Email (verified)</label>
            <input className="input opacity-65" value={user?.email || ''} disabled />
          </div>
          <div>
            <label className="label">Phone Number (optional)</label>
            <input className="input" value={profile.phone_number} onChange={(e) => setProfile({ ...profile, phone_number: e.target.value })} />
          </div>
          <div>
            <label className="label">Occupation</label>
            <input className="input" value={profile.occupation} onChange={(e) => setProfile({ ...profile, occupation: e.target.value })} />
          </div>
          <div>
            <label className="label">Current Balance (₹)</label>
            <input type="number" step="0.01" className="input" value={profile.current_balance} onChange={(e) => setProfile({ ...profile, current_balance: e.target.value })} />
          </div>
          <div>
            <label className="label">Monthly Income (₹)</label>
            <input type="number" step="0.01" className="input" value={profile.monthly_income} onChange={(e) => setProfile({ ...profile, monthly_income: e.target.value })} />
          </div>
          <div>
            <label className="label">Monthly Savings Target (₹)</label>
            <input type="number" step="0.01" className="input" value={profile.monthly_savings_target} onChange={(e) => setProfile({ ...profile, monthly_savings_target: e.target.value })} />
          </div>
          <div>
            <label className="label">Emergency Fund Target (₹)</label>
            <input type="number" step="0.01" className="input" value={profile.emergency_fund_target} onChange={(e) => setProfile({ ...profile, emergency_fund_target: e.target.value })} />
          </div>
        </div>
        <div className="flex justify-end">
          <button type="submit" className="btn-primary">Save Profile</button>
        </div>
      </form>

      <form onSubmit={savePrefs} className="card p-6 space-y-4">
        <h2 className="text-base font-bold">Notifications & Appearance</h2>
        <div className="grid sm:grid-cols-2 gap-3 text-sm">
          {[
            { k: 'budget_alerts', l: 'Budget warning & exceeded alerts' },
            { k: 'subscription_reminders', l: 'Upcoming subscription & EMI reminders' },
            { k: 'low_balance_alerts', l: 'Low balance alerts' },
            { k: 'ai_insights_enabled', l: 'Personalized AI financial insights' },
          ].map((item) => (
            <label key={item.k} className="flex items-center gap-2.5 rounded-xl border border-slate-200 dark:border-slate-700 p-3 cursor-pointer">
              <input type="checkbox" checked={Boolean(prefs[item.k])} onChange={(e) => setPrefs({ ...prefs, [item.k]: e.target.checked })} />
              {item.l}
            </label>
          ))}
        </div>
        <div className="grid sm:grid-cols-2 gap-4 pt-2">
          <div>
            <label className="label">Low Balance Alert Threshold (₹)</label>
            <input type="number" min="0" className="input" value={prefs.low_balance_threshold} onChange={(e) => setPrefs({ ...prefs, low_balance_threshold: e.target.value })} />
          </div>
          <div>
            <label className="label">Theme Mode</label>
            <select className="input" value={theme} onChange={(e) => setTheme(e.target.value)}>
              <option value="light">Light Mode</option>
              <option value="dark">Dark Mode</option>
              <option value="system">System Preference</option>
            </select>
          </div>
        </div>
        <div className="flex justify-end">
          <button type="submit" className="btn-emerald">Save Preferences</button>
        </div>
      </form>
    </div>
  )
}

export function SecurityPrivacyPage() {
  const { logout } = useAuth()
  const navigate = useNavigate()
  const [sessions, setSessions] = useState([])
  const [statements, setStatements] = useState([])
  const [auditLogs, setAuditLogs] = useState([])
  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '', confirm_password: '' })
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  const load = async () => {
    try {
      const [s, st, al] = await Promise.all([
        api.get('/auth/sessions'),
        api.get('/imports/statements'),
        api.get('/users/privacy/audit-logs'),
      ])
      setSessions(s.data)
      setStatements(st.data)
      setAuditLogs(al.data)
    } catch {
      // silent
    }
  }

  useEffect(() => { load() }, [])

  const changePw = async (e) => {
    e.preventDefault()
    setMsg('')
    setErr('')
    try {
      await api.post('/auth/change-password', pwForm)
      setPwForm({ current_password: '', new_password: '', confirm_password: '' })
      setMsg('Password changed successfully.')
    } catch (error) {
      setErr(extractErrorMessage(error))
    }
  }

  const logoutAll = async () => {
    if (!window.confirm('Revoke all active sessions on every device?')) return
    await api.post('/auth/logout-all')
    await logout()
    navigate('/login')
  }

  const exportPersonalData = async () => {
    const res = await api.get('/users/privacy/export', { responseType: 'blob' })
    const url = window.URL.createObjectURL(new Blob([res.data]))
    const a = document.createElement('a')
    a.href = url
    a.download = 'cashbuddy-personal-data.json'
    a.click()
    window.URL.revokeObjectURL(url)
  }

  const deleteStatement = async (id) => {
    if (!window.confirm('Delete this uploaded statement file permanently?')) return
    await api.delete(`/imports/statements/${id}`)
    load()
  }

  const deleteAccount = async () => {
    const confirmText = window.prompt('Type DELETE to permanently delete your account and all financial data.')
    if (confirmText !== 'DELETE') return
    await api.delete('/users/privacy/account')
    await logout()
    navigate('/')
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <PageHeader title="Security & Privacy" subtitle="Control your password, active sessions, uploaded statements, data exports, and account deletion." />

      {msg && <AlertBanner type="success" onClose={() => setMsg('')}>{msg}</AlertBanner>}
      {err && <AlertBanner type="error" onClose={() => setErr('')}>{err}</AlertBanner>}

      <form onSubmit={changePw} className="card p-6 space-y-4">
        <h2 className="text-base font-bold flex items-center gap-2"><KeyRound className="h-4 w-4 text-blue-600" /> Change Password</h2>
        <div className="grid sm:grid-cols-3 gap-3">
          <input type="password" required className="input" placeholder="Current password" value={pwForm.current_password} onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })} />
          <input type="password" required className="input" placeholder="New password" value={pwForm.new_password} onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })} />
          <input type="password" required className="input" placeholder="Confirm new password" value={pwForm.confirm_password} onChange={(e) => setPwForm({ ...pwForm, confirm_password: e.target.value })} />
        </div>
        <button type="submit" className="btn-primary text-xs">Update Password</button>
      </form>

      <div className="card p-6 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-bold flex items-center gap-2"><Monitor className="h-4 w-4 text-emerald-500" /> Active Sessions ({sessions.length})</h2>
          <button onClick={logoutAll} className="btn-secondary text-xs text-red-600"><LogOut className="h-3.5 w-3.5" /> Logout all devices</button>
        </div>
        <div className="space-y-2 text-xs">
          {sessions.map((s) => (
            <div key={s.id} className="flex justify-between rounded-xl bg-slate-50 dark:bg-slate-800/50 px-4 py-2.5">
              <span className="truncate max-w-md font-medium">{s.user_agent}</span>
              <span className="text-slate-500">{s.ip_address} · {formatDate(s.created_at)}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="card p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold flex items-center gap-2"><ShieldCheck className="h-4 w-4 text-blue-600" /> Privacy & Data Portability</h2>
            <p className="text-xs text-slate-500 mt-0.5">Download a complete JSON archive of your account and financial records.</p>
          </div>
          <button onClick={exportPersonalData} className="btn-secondary text-xs"><Download className="h-4 w-4" /> Download My Data</button>
        </div>

        {statements.length > 0 && (
          <div className="pt-3 border-t border-slate-100 dark:border-slate-800">
            <p className="label">Uploaded Bank Statements</p>
            <div className="space-y-2 mt-2">
              {statements.map((st) => (
                <div key={st.id} className="flex items-center justify-between text-xs rounded-xl bg-slate-50 dark:bg-slate-800/50 px-4 py-2.5">
                  <span className="font-medium flex items-center gap-2"><FileSpreadsheet className="h-4 w-4 text-slate-400" /> {st.original_filename}</span>
                  <button onClick={() => deleteStatement(st.id)} className="text-red-500 hover:underline flex items-center gap-1"><Trash2 className="h-3.5 w-3.5" /> Delete file</button>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>

      <div className="card p-6 space-y-3">
        <h2 className="text-base font-bold">Recent Security Audit Log</h2>
        <div className="max-h-48 overflow-y-auto space-y-1.5 text-xs">
          {auditLogs.map((l) => (
            <div key={l.id} className="flex justify-between py-1.5 border-b border-slate-100 dark:border-slate-800">
              <span className="font-mono text-slate-700 dark:text-slate-300">{l.action}</span>
              <span className="text-slate-400">{l.ip_address} · {formatDate(l.created_at)}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="card p-6 border-red-200 dark:border-red-900 bg-red-50/40 dark:bg-red-950/20 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="font-bold text-red-700 dark:text-red-400 flex items-center gap-2"><ShieldAlert className="h-4 w-4" /> Danger Zone: Delete Account</h3>
          <p className="text-xs text-red-600/80 dark:text-red-300/80 mt-0.5">Permanently removes your profile, transactions, budgets, goals, and uploaded statements.</p>
        </div>
        <button onClick={deleteAccount} className="btn-danger text-xs">Delete My Account</button>
      </div>
    </div>
  )
}

export function ConnectedAccountsPage() {
  const [info, setInfo] = useState(null)
  const navigate = useNavigate()

  useEffect(() => {
    api.get('/connected-accounts/status').then((r) => setInfo(r.data)).catch(() => {})
  }, [])

  return (
    <div className="space-y-6 max-w-4xl">
      <PageHeader
        title="Connected Accounts & Data Sources"
        subtitle="Consent-driven ingestion architecture designed for safety and future Account Aggregator compatibility."
      />

      <div className="grid sm:grid-cols-2 gap-4">
        <div className="card p-6 space-y-3 border-emerald-200 dark:border-emerald-900">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-base">Available Now</h2>
            <Badge variant="green">Active</Badge>
          </div>
          <ul className="space-y-2 text-sm text-slate-600 dark:text-slate-300">
            {(info?.supported_now || ['Manual Entry', 'CSV Import', 'XLSX Import', 'Text PDF Import']).map((item) => (
              <li key={item} className="flex items-center gap-2"><CheckCircle2 className="h-4 w-4 text-emerald-500" /> {item}</li>
            ))}
          </ul>
          <button onClick={() => navigate('/imports')} className="btn-primary w-full mt-2">
            <Upload className="h-4 w-4" /> Upload Bank Statement
          </button>
        </div>

        <div className="card p-6 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-base flex items-center gap-2"><Link2 className="h-4 w-4 text-blue-600" /> Indian Account Aggregator</h2>
            <Badge variant="amber">Coming Soon</Badge>
          </div>
          <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
            {info?.account_aggregator?.label || 'Coming Soon – Requires eligible regulated ecosystem participation and integration partners.'}
          </p>
          <div className="rounded-xl bg-slate-50 dark:bg-slate-800/60 p-3.5 text-xs text-slate-500">
            <p className="font-semibold text-slate-700 dark:text-slate-300 mb-1">CashBuddy AI will NEVER request:</p>
            <p>{(info?.account_aggregator?.never_requested || ['UPI PIN', 'ATM PIN', 'Net Banking Password', 'Bank OTP', 'Card PIN']).join(' · ')}</p>
          </div>
        </div>
      </div>

      {info?.integrations && (
        <div className="card p-6">
          <h2 className="text-base font-bold mb-3">Backend Integration Status</h2>
          <div className="grid sm:grid-cols-2 gap-3 text-sm">
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 flex items-center justify-between">
              <div>
                <p className="font-semibold">Email Delivery ({info.integrations.email_provider})</p>
                <p className="text-xs text-slate-500">OTP verification & password reset emails</p>
              </div>
              <Badge variant={info.integrations.email_configured ? 'green' : 'amber'}>
                {info.integrations.email_configured ? 'Configured' : 'Env Required'}
              </Badge>
            </div>
            <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 flex items-center justify-between">
              <div>
                <p className="font-semibold">AI LLM Provider ({info.integrations.ai_provider})</p>
                <p className="text-xs text-slate-500">Natural-language assistant explanations</p>
              </div>
              <Badge variant={info.integrations.ai_configured ? 'green' : 'blue'}>
                {info.integrations.ai_configured ? 'Connected' : 'Local Fallback'}
              </Badge>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
