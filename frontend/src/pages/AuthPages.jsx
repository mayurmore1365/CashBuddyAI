import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowRight, KeyRound, MailCheck, ShieldCheck } from 'lucide-react'
import Logo from '../components/Logo'
import { AlertBanner } from '../components/UI'
import { useAuth } from '../context/AuthContext'
import api from '../services/api'
import { extractErrorMessage } from '../utils/format'

function AuthShell({ title, subtitle, children, footer }) {
  return (
    <div className="min-h-screen flex flex-col justify-center items-center px-4 py-12 bg-gradient-to-br from-slate-50 via-white to-blue-50/40 dark:from-slate-950 dark:via-slate-950 dark:to-slate-900">
      <Link to="/" className="mb-8">
        <Logo />
      </Link>
      <div className="card w-full max-w-md p-7 sm:p-8 shadow-lg">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">{title}</h1>
        {subtitle && <p className="text-sm text-slate-500 dark:text-slate-400 mt-1 mb-6">{subtitle}</p>}
        {children}
      </div>
      {footer && <div className="mt-6 text-sm text-slate-600 dark:text-slate-400">{footer}</div>}
    </div>
  )
}

export function RegisterPage() {
  const navigate = useNavigate()
  const [form, setForm] = useState({ full_name: '', email: '', password: '', confirm_password: '' })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (form.password !== form.confirm_password) {
      setError('Passwords do not match.')
      return
    }
    setLoading(true)
    try {
      const { data } = await api.post('/auth/register', form)
      navigate('/verify-otp', {
        state: {
          email: form.email.trim().toLowerCase(),
          message: data.message,
          emailDelivered: data.email_delivered,
          devOtpPreview: data.dev_otp_preview || null,
        },
      })
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell
      title="Create your account"
      subtitle="Start tracking your cash flow intelligently in under 2 minutes."
      footer={<span>Already have an account? <Link to="/login" className="font-semibold text-blue-600 hover:underline">Sign in</Link></span>}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner type="error">{error}</AlertBanner>}
        <div>
          <label className="label">Full Name</label>
          <input className="input" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="Aarav Sharma" />
        </div>
        <div>
          <label className="label">Email Address</label>
          <input type="email" className="input" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="you@example.com" />
        </div>
        <div>
          <label className="label">Password</label>
          <input type="password" className="input" required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="Min 8 chars, upper, lower & digit" />
        </div>
        <div>
          <label className="label">Confirm Password</label>
          <input type="password" className="input" required value={form.confirm_password} onChange={(e) => setForm({ ...form, confirm_password: e.target.value })} placeholder="Re-enter password" />
        </div>
        <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
          {loading ? 'Creating account...' : <>Continue to Verification <ArrowRight className="h-4 w-4" /></>}
        </button>
      </form>
      <p className="text-[11px] text-slate-400 mt-5 text-center flex items-center justify-center gap-1.5">
        <ShieldCheck className="h-3.5 w-3.5 text-emerald-500" /> Password hashed securely with Argon2id
      </p>
    </AuthShell>
  )
}

export function VerifyOTPPage() {
  const navigate = useNavigate()
  const { acceptSession } = useAuth()
  const state = window.history.state?.usr || {}
  const [email, setEmail] = useState(state.email || '')
  const [otp, setOtp] = useState('')
  const [info, setInfo] = useState(state.message || '')
  const [devPreview, setDevPreview] = useState(state.devOtpPreview || null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [resending, setResending] = useState(false)

  const handleVerify = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const { data } = await api.post('/auth/verify-otp', { email: email.trim().toLowerCase(), otp: otp.trim() })
      acceptSession(data)
      navigate(data.user.onboarding_completed ? '/dashboard' : '/onboarding')
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  const handleResend = async () => {
    setError('')
    setResending(true)
    try {
      const { data } = await api.post('/auth/resend-otp', { email: email.trim().toLowerCase() })
      setInfo(data.message)
      if (data.dev_otp_preview) setDevPreview(data.dev_otp_preview)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setResending(false)
    }
  }

  return (
    <AuthShell
      title="Verify your email"
      subtitle="Enter the 6-digit single-use verification code (valid for 5 minutes)."
      footer={<Link to="/login" className="font-semibold text-blue-600 hover:underline">Back to Sign in</Link>}
    >
      <form onSubmit={handleVerify} className="space-y-4">
        <div className="flex items-center justify-center mb-2">
          <div className="h-12 w-12 rounded-2xl bg-emerald-50 dark:bg-emerald-950/50 text-emerald-600 flex items-center justify-center">
            <MailCheck className="h-6 w-6" />
          </div>
        </div>
        {info && <AlertBanner type="info">{info}</AlertBanner>}
        {devPreview && (
          <AlertBanner type="warning" title="Development Mode OTP Preview">
            Email provider is not configured. Use code: <span className="font-mono font-bold text-base tracking-widest">{devPreview}</span>
          </AlertBanner>
        )}
        {error && <AlertBanner type="error">{error}</AlertBanner>}
        <div>
          <label className="label">Email Address</label>
          <input type="email" className="input" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div>
          <label className="label">6-Digit OTP</label>
          <input
            className="input text-center font-mono text-xl tracking-[0.5em]"
            maxLength={6}
            required
            placeholder="000000"
            value={otp}
            onChange={(e) => setOtp(e.target.value.replace(/\D/g, ''))}
          />
        </div>
        <button type="submit" disabled={loading || otp.length !== 6} className="btn-emerald w-full py-2.5">
          {loading ? 'Verifying...' : 'Verify & Continue'}
        </button>
        <button type="button" onClick={handleResend} disabled={resending || !email} className="btn-secondary w-full py-2 text-xs">
          {resending ? 'Sending...' : 'Resend verification code'}
        </button>
      </form>
    </AuthShell>
  )
}

export function LoginPage() {
  const navigate = useNavigate()
  const { login } = useAuth()
  const [form, setForm] = useState({ email: '', password: '', remember_me: true })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      const user = await login(form.email.trim().toLowerCase(), form.password, form.remember_me)
      navigate(user.onboarding_completed ? '/dashboard' : '/onboarding')
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell
      title="Welcome back"
      subtitle="Sign in to your CashBuddy AI workspace."
      footer={<span>New to CashBuddy AI? <Link to="/register" className="font-semibold text-blue-600 hover:underline">Create an account</Link></span>}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner type="error">{error}</AlertBanner>}
        <div>
          <label className="label">Email Address</label>
          <input type="email" className="input" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="you@example.com" />
        </div>
        <div>
          <div className="flex items-center justify-between mb-1.5">
            <label className="label mb-0">Password</label>
            <Link to="/forgot-password" className="text-xs font-semibold text-blue-600 hover:underline">Forgot password?</Link>
          </div>
          <input type="password" className="input" required value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} placeholder="••••••••" />
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
          <input type="checkbox" checked={form.remember_me} onChange={(e) => setForm({ ...form, remember_me: e.target.checked })} className="rounded" />
          Keep me signed in securely
        </label>
        <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
          {loading ? 'Signing in...' : 'Sign in'}
        </button>
      </form>
    </AuthShell>
  )
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [devToken, setDevToken] = useState('')
  const [error, setError] = useState('')

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setMessage('')
    setLoading(true)
    try {
      const { data } = await api.post('/auth/forgot-password', { email: email.trim().toLowerCase() })
      setMessage(data.message)
      if (data.dev_reset_token_preview) setDevToken(data.dev_reset_token_preview)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell
      title="Forgot password?"
      subtitle="Enter your registered email and we'll send a single-use reset link."
      footer={<Link to="/login" className="font-semibold text-blue-600 hover:underline">Back to Sign in</Link>}
    >
      <form onSubmit={handleSubmit} className="space-y-4">
        {error && <AlertBanner type="error">{error}</AlertBanner>}
        {message && <AlertBanner type="success">{message}</AlertBanner>}
        {devToken && (
          <AlertBanner type="warning" title="Development Mode Reset Link">
            <Link to={`/reset-password?token=${encodeURIComponent(devToken)}`} className="underline font-semibold">
              Click here to reset password
            </Link>
          </AlertBanner>
        )}
        <div>
          <label className="label">Email Address</label>
          <input type="email" className="input" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@example.com" />
        </div>
        <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
          {loading ? 'Sending link...' : 'Send reset link'}
        </button>
      </form>
    </AuthShell>
  )
}

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [token, setToken] = useState(params.get('token') || '')
  const [form, setForm] = useState({ new_password: '', confirm_password: '' })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [done, setDone] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setLoading(true)
    try {
      await api.post('/auth/reset-password', { token: token.trim(), ...form })
      setDone(true)
      setTimeout(() => navigate('/login'), 1800)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell title="Reset your password" subtitle="Choose a strong new password for your account.">
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="flex justify-center mb-1">
          <div className="h-11 w-11 rounded-2xl bg-blue-50 dark:bg-blue-950/50 text-blue-600 flex items-center justify-center">
            <KeyRound className="h-5 w-5" />
          </div>
        </div>
        {error && <AlertBanner type="error">{error}</AlertBanner>}
        {done && <AlertBanner type="success">Password updated! Redirecting to login...</AlertBanner>}
        {!params.get('token') && (
          <div>
            <label className="label">Reset Token</label>
            <input className="input" required value={token} onChange={(e) => setToken(e.target.value)} />
          </div>
        )}
        <div>
          <label className="label">New Password</label>
          <input type="password" className="input" required value={form.new_password} onChange={(e) => setForm({ ...form, new_password: e.target.value })} />
        </div>
        <div>
          <label className="label">Confirm New Password</label>
          <input type="password" className="input" required value={form.confirm_password} onChange={(e) => setForm({ ...form, confirm_password: e.target.value })} />
        </div>
        <button type="submit" disabled={loading || done} className="btn-primary w-full py-2.5">
          {loading ? 'Updating...' : 'Update Password'}
        </button>
      </form>
    </AuthShell>
  )
}
