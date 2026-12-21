import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  FileSpreadsheet,
  HeartPulse,
  Lock,
  Moon,
  PieChart,
  Repeat,
  ShieldCheck,
  Sparkles,
  Sun,
  Target,
  TrendingUp,
} from 'lucide-react'
import { useState } from 'react'
import Logo from '../components/Logo'
import { useTheme } from '../context/ThemeContext'

const FEATURES = [
  { icon: FileSpreadsheet, title: 'Smart Expense Tracking', desc: 'Log manually or import CSV, XLSX, and text-based PDF bank statements with automatic duplicate detection.' },
  { icon: Sparkles, title: 'AI Transaction Categorization', desc: '4-layer hybrid categorization combining user rules, Indian merchant keywords, and Scikit-learn ML.' },
  { icon: Activity, title: 'Cash Flow Forecasting', desc: '7-day, 30-day, and 3-month projections with transparent uncertainty ranges and shortage warnings.' },
  { icon: PieChart, title: 'Smart Budget Planning', desc: 'Category-wise monthly budgets with customizable 70%, 90%, and 100% alert thresholds.' },
  { icon: Target, title: 'Savings Recommendations', desc: 'Track goals separately from bank transactions to avoid double counting and estimate completion dates.' },
  { icon: HeartPulse, title: 'Financial Health Score', desc: 'Transparent 0–100 educational wellness score across savings rate, budgets, stability, and reserves.' },
  { icon: Repeat, title: 'Recurring Payment Detection', desc: 'Spot subscriptions automatically and match scheduled bills against real imported transactions.' },
  { icon: Bot, title: 'AI Financial Assistant', desc: 'Ask questions in plain English. Every figure is computed by our verified backend query engine.' },
]

const STEPS = [
  { num: '01', title: 'Connect or upload your financial data', desc: 'Start with onboarding details, manual entries, or upload CSV/XLSX/PDF bank statements privately.' },
  { num: '02', title: 'CashBuddy analyzes your behaviour', desc: 'Hybrid rules and ML organize spending, detect recurring charges, and measure monthly savings.' },
  { num: '03', title: 'Receive insights & predictions', desc: 'Understand Safe-to-Spend, upcoming payment pressure, cash-flow forecasts, and health score breakdowns.' },
  { num: '04', title: 'Make smarter financial decisions', desc: 'Test hypothetical purchases in the What-If Simulator and ask the AI copilot before committing.' },
]

const FAQS = [
  { q: 'Does CashBuddy AI ever ask for my UPI PIN, ATM PIN, or bank password?', a: 'Never. CashBuddy AI never requests banking credentials, PINs, or net banking passwords. In the MVP, you upload statements you download from your bank or add transactions manually.' },
  { q: 'Is the Financial Health Score an official credit score?', a: 'No. It is CashBuddy AI’s own transparent educational wellness indicator (0–100) based on your tracked income, expenses, budgets, and savings goals.' },
  { q: 'Does the AI assistant make up or guess financial numbers?', a: 'No. All financial calculations are performed strictly by our Python backend query engine for your authenticated account. The LLM only explains verified backend results.' },
  { q: 'How does Account Aggregator integration work?', a: 'Automated live bank sync via India’s Account Aggregator framework is planned as a future module requiring eligible regulated ecosystem participation and integration partners.' },
]

export default function LandingPage() {
  const { theme, toggleTheme } = useTheme()
  const [openFaq, setOpenFaq] = useState(0)

  return (
    <div className="min-h-screen bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100">
      {/* Header */}
      <header className="sticky top-0 z-40 bg-white/85 dark:bg-slate-950/85 backdrop-blur-md border-b border-slate-200/70 dark:border-slate-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <Logo />
          <nav className="hidden md:flex items-center gap-7 text-sm font-medium text-slate-600 dark:text-slate-300">
            <a href="#features" className="hover:text-navy-900 dark:hover:text-white">Features</a>
            <a href="#how-it-works" className="hover:text-navy-900 dark:hover:text-white">How It Works</a>
            <a href="#security" className="hover:text-navy-900 dark:hover:text-white">Security</a>
            <a href="#faq" className="hover:text-navy-900 dark:hover:text-white">FAQ</a>
          </nav>
          <div className="flex items-center gap-2.5">
            <button onClick={toggleTheme} className="p-2 rounded-xl text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800">
              {theme === 'dark' ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
            <Link to="/login" className="btn-secondary py-2 px-3.5 text-sm hidden sm:inline-flex">Sign in</Link>
            <Link to="/register" className="btn-primary py-2 px-4 text-sm">Get Started</Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden bg-gradient-to-b from-slate-50 via-white to-white dark:from-slate-900/60 dark:via-slate-950 dark:to-slate-950 py-16 lg:py-24">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid lg:grid-cols-12 gap-12 items-center">
          <div className="lg:col-span-6 space-y-6">
            <span className="inline-flex items-center gap-2 rounded-full border border-emerald-200 dark:border-emerald-900 bg-emerald-50 dark:bg-emerald-950/50 px-3.5 py-1 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
              <Sparkles className="h-3.5 w-3.5" /> Track Better. Spend Smarter. Save More.
            </span>
            <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight text-navy-900 dark:text-white leading-[1.08]">
              Take Control of Your Money with <span className="text-blue-600 dark:text-blue-400">AI</span>.
            </h1>
            <p className="text-lg text-slate-600 dark:text-slate-300 leading-relaxed max-w-xl">
              Understand your spending, predict your cash flow, and build better financial habits with your personal AI financial copilot built for India.
            </p>
            <div className="flex flex-wrap gap-3 pt-2">
              <Link to="/register" className="btn-primary px-6 py-3 text-base">
                Get Started <ArrowRight className="h-4 w-4" />
              </Link>
              <a href="#features" className="btn-secondary px-6 py-3 text-base">
                Explore Features
              </a>
            </div>
            <div className="flex flex-wrap gap-x-6 gap-y-2 pt-3 text-xs font-medium text-slate-500 dark:text-slate-400">
              <span className="flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" /> INR & Indian formatting</span>
              <span className="flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" /> CSV, XLSX & PDF import</span>
              <span className="flex items-center gap-1.5"><CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" /> Zero banking PINs required</span>
            </div>
          </div>

          {/* Product Preview Mockup (explicitly labeled as illustrative preview) */}
          <div className="lg:col-span-6">
            <div className="card p-5 sm:p-6 shadow-xl border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">Illustrative Product Preview</p>
                  <p className="text-sm font-bold text-slate-900 dark:text-white mt-0.5">Personal Financial Overview</p>
                </div>
                <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300">
                  INR (₹)
                </span>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 mb-5">
                {[
                  { label: 'Balance', val: '₹84,500', c: 'text-slate-900 dark:text-white' },
                  { label: 'Safe-to-Spend', val: '₹31,200', c: 'text-emerald-600 dark:text-emerald-400' },
                  { label: 'Savings Rate', val: '28.4%', c: 'text-blue-600 dark:text-blue-400' },
                ].map((m) => (
                  <div key={m.label} className="rounded-xl bg-slate-50 dark:bg-slate-800/70 p-3.5 border border-slate-100 dark:border-slate-700/60">
                    <p className="text-[11px] font-medium text-slate-500 uppercase">{m.label}</p>
                    <p className={`text-lg font-bold mt-1 ${m.c}`}>{m.val}</p>
                  </div>
                ))}
              </div>
              <div className="rounded-xl bg-slate-50 dark:bg-slate-800/50 p-4 border border-slate-100 dark:border-slate-700/50 mb-4">
                <div className="flex items-center justify-between text-xs text-slate-500 mb-3">
                  <span className="font-semibold text-slate-700 dark:text-slate-300">30-Day Cash Flow Trajectory</span>
                  <TrendingUp className="h-3.5 w-3.5 text-emerald-500" />
                </div>
                <div className="flex items-end gap-2 h-24">
                  {[42, 50, 48, 61, 58, 72, 69, 80, 76, 86, 82, 92].map((h, i) => (
                    <div key={i} className="flex-1 rounded-t-md bg-gradient-to-t from-navy-900 to-blue-500 dark:from-blue-700 dark:to-emerald-400 opacity-90" style={{ height: `${h}%` }} />
                  ))}
                </div>
              </div>
              <div className="rounded-xl bg-navy-900 text-white p-4 flex items-start gap-3">
                <Bot className="h-5 w-5 text-emerald-400 shrink-0 mt-0.5" />
                <p className="text-xs leading-relaxed text-slate-200">
                  “Where is my money going?” — Your top expense categories are calculated directly from your database with personalized recommendations and hypothetical What-If simulations.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Three Core Questions */}
      <section className="py-12 border-y border-slate-200/70 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/40">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid md:grid-cols-3 gap-6">
          {[
            { q: '01 · Where is my money going?', a: 'Automatic categorization, spending breakdowns, and merchant-level insights.' },
            { q: '02 · Where will my money go next?', a: 'Cash-flow forecasting, upcoming recurring payment alerts, and shortage detection.' },
            { q: '03 · How can I save more money?', a: 'Safe-to-Spend limits, What-If simulations, budget warnings, and grounded AI coaching.' },
          ].map((item) => (
            <div key={item.q} className="card p-6">
              <p className="text-sm font-bold text-blue-600 dark:text-blue-400 mb-1.5">{item.q}</p>
              <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">{item.a}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Features */}
      <section id="features" className="py-20 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center max-w-2xl mx-auto mb-14">
          <p className="text-xs font-bold uppercase tracking-widest text-emerald-600 mb-2">Platform Capabilities</p>
          <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight">Everything you need for financial clarity</h2>
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
          {FEATURES.map(({ icon: Icon, title, desc }) => (
            <div key={title} className="card-hover p-6">
              <div className="h-10 w-10 rounded-xl bg-navy-50 dark:bg-slate-800 text-navy-900 dark:text-blue-400 flex items-center justify-center mb-4">
                <Icon className="h-5 w-5" />
              </div>
              <h3 className="text-base font-bold mb-2">{title}</h3>
              <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section id="how-it-works" className="py-20 bg-slate-50 dark:bg-slate-900/40 border-y border-slate-200/70 dark:border-slate-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-14">
            <p className="text-xs font-bold uppercase tracking-widest text-blue-600 mb-2">How It Works</p>
            <h2 className="text-3xl sm:text-4xl font-extrabold tracking-tight">Four simple steps to smarter habits</h2>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6">
            {STEPS.map((s) => (
              <div key={s.num} className="card p-6 relative">
                <span className="text-3xl font-black text-slate-200 dark:text-slate-800">{s.num}</span>
                <h3 className="text-base font-bold mt-2 mb-2">{s.title}</h3>
                <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">{s.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Security */}
      <section id="security" className="py-20 max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="card p-8 sm:p-12 bg-gradient-to-br from-navy-900 via-navy-800 to-slate-900 text-white border-0">
          <div className="grid lg:grid-cols-2 gap-10 items-center">
            <div>
              <div className="inline-flex items-center gap-2 text-emerald-400 text-xs font-bold uppercase tracking-wider mb-3">
                <ShieldCheck className="h-4 w-4" /> Security & Privacy First
              </div>
              <h2 className="text-3xl font-extrabold tracking-tight mb-4">Your financial data stays strictly yours</h2>
              <p className="text-slate-300 text-sm leading-relaxed mb-6">
                Built with Argon2id password hashing, rotating JWT refresh tokens, single-use hashed OTP verification, strict user-level backend authorization, decimal-safe monetary storage, and full data export & deletion controls.
              </p>
              <Link to="/register" className="btn-emerald px-5 py-2.5">Create Secure Account</Link>
            </div>
            <div className="grid sm:grid-cols-2 gap-4">
              {[
                { icon: Lock, t: 'No Bank Credentials', d: 'Never asks for UPI PIN, ATM PIN, net banking password, or bank OTP.' },
                { icon: ShieldCheck, t: 'Strict User Isolation', d: 'Every query is scoped exclusively to the authenticated user.' },
                { icon: Bot, t: 'Safe AI Grounding', d: 'LLM never runs arbitrary SQL or sees raw bank statements or secrets.' },
                { icon: FileSpreadsheet, t: 'Data Portability', d: 'Export CSV, PDF, or JSON archives anytime, or delete your account.' },
              ].map(({ icon: Icon, t, d }) => (
                <div key={t} className="rounded-xl bg-white/10 p-4 border border-white/10">
                  <Icon className="h-5 w-5 text-emerald-400 mb-2" />
                  <h4 className="text-sm font-bold mb-1">{t}</h4>
                  <p className="text-xs text-slate-300 leading-relaxed">{d}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* FAQ */}
      <section id="faq" className="py-16 max-w-3xl mx-auto px-4 sm:px-6 lg:px-8">
        <h2 className="text-3xl font-extrabold text-center mb-10">Frequently Asked Questions</h2>
        <div className="space-y-3">
          {FAQS.map((f, idx) => (
            <div key={f.q} className="card overflow-hidden">
              <button
                onClick={() => setOpenFaq(openFaq === idx ? -1 : idx)}
                className="w-full px-5 py-4 text-left flex items-center justify-between gap-4 font-semibold text-sm"
              >
                {f.q}
                <ChevronDown className={`h-4 w-4 shrink-0 transition ${openFaq === idx ? 'rotate-180' : ''}`} />
              </button>
              {openFaq === idx && (
                <div className="px-5 pb-4 text-sm text-slate-600 dark:text-slate-400 leading-relaxed border-t border-slate-100 dark:border-slate-800 pt-3">
                  {f.a}
                </div>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200 dark:border-slate-800 py-10">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-sm text-slate-500">
          <Logo />
          <p className="text-center">Track Better. Spend Smarter. Save More. © {new Date().getFullYear()} CashBuddy AI</p>
          <div className="flex items-center gap-5">
            <Link to="/login" className="hover:text-slate-900 dark:hover:text-white">Sign in</Link>
            <Link to="/register" className="hover:text-slate-900 dark:hover:text-white">Register</Link>
          </div>
        </div>
      </footer>
    </div>
  )
}
