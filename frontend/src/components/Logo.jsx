import { Sparkles } from 'lucide-react'

export default function Logo({ compact = false, light = false }) {
  return (
    <div className="inline-flex items-center gap-2.5 select-none">
      <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-navy-900 via-blue-700 to-emerald-500 flex items-center justify-center shadow-sm">
        <Sparkles className="h-5 w-5 text-white" strokeWidth={2.2} />
      </div>
      {!compact && (
        <div className="leading-none">
          <span className={`text-lg font-extrabold tracking-tight ${light ? 'text-white' : 'text-slate-900 dark:text-white'}`}>
            CashBuddy <span className="text-emerald-500">AI</span>
          </span>
        </div>
      )}
    </div>
  )
}
