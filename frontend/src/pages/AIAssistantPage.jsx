import { useEffect, useRef, useState } from 'react'
import { Bot, Loader2, Plus, Send, ShieldCheck, Trash2, User } from 'lucide-react'
import { AlertBanner, Badge, PageHeader } from '../components/UI'
import api from '../services/api'
import { extractErrorMessage } from '../utils/format'

const SUGGESTED = [
  'Where is most of my money going this month?',
  'Compare my spending with last month.',
  'Can I afford a ₹20,000 purchase?',
  'Which subscriptions are costing me the most?',
  'What is my Safe-to-Spend limit?',
  'What will my balance look like next month?',
]

function renderFormattedText(text) {
  return text.split('\n').map((line, idx) => {
    const parts = line.split(/(\*\*.*?\*\*)/g)
    return (
      <p key={idx} className={line.trim() === '' ? 'h-2' : 'leading-relaxed'}>
        {parts.map((part, i) =>
          part.startsWith('**') && part.endsWith('**') ? (
            <strong key={i} className="font-semibold">{part.slice(2, -2)}</strong>
          ) : (
            <span key={i}>{part.replace(/^_|_$/g, '')}</span>
          )
        )}
      </p>
    )
  })
}

export default function AIAssistantPage() {
  const [sessions, setSessions] = useState([])
  const [activeSessionId, setActiveSessionId] = useState(null)
  const [messages, setMessages] = useState([])
  const [statusInfo, setStatusInfo] = useState(null)
  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const endRef = useRef(null)

  const loadSessions = async () => {
    try {
      const [sRes, stRes] = await Promise.all([api.get('/ai/sessions'), api.get('/ai/status')])
      setSessions(sRes.data)
      setStatusInfo(stRes.data)
      if (!activeSessionId && sRes.data.length > 0) {
        selectSession(sRes.data[0].id)
      }
    } catch {
      // silent
    }
  }

  useEffect(() => { loadSessions() }, [])
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages, sending])

  const selectSession = async (id) => {
    setActiveSessionId(id)
    try {
      const { data } = await api.get(`/ai/history?session_id=${id}`)
      setMessages(data)
    } catch (err) {
      setError(extractErrorMessage(err))
    }
  }

  const startNewChat = () => {
    setActiveSessionId(null)
    setMessages([])
    setError('')
  }

  const deleteSession = async (id, e) => {
    e.stopPropagation()
    await api.delete(`/ai/sessions/${id}`)
    if (activeSessionId === id) startNewChat()
    setSessions((prev) => prev.filter((s) => s.id !== id))
  }

  const sendMessage = async (textToSend) => {
    const msg = (textToSend ?? input).trim()
    if (!msg || sending) return
    setError('')
    setInput('')
    setMessages((prev) => [...prev, { id: `tmp-${Date.now()}`, role: 'user', content: msg }])
    setSending(true)
    try {
      const { data } = await api.post('/ai/chat', {
        message: msg,
        session_id: activeSessionId,
      })
      if (!activeSessionId) {
        setActiveSessionId(data.session_id)
        const sRes = await api.get('/ai/sessions')
        setSessions(sRes.data)
      }
      setMessages((prev) => [...prev, data.message])
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setSending(false)
    }
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI Financial Assistant"
        subtitle="Ask natural-language questions grounded strictly in verified backend calculations."
        actions={
          statusInfo && (
            <Badge variant={statusInfo.external_llm_configured ? 'green' : 'blue'}>
              {statusInfo.external_llm_configured ? `LLM Connected (${statusInfo.model})` : 'Local Grounded Query Engine'}
            </Badge>
          )
        }
      />

      {error && <AlertBanner type="error" onClose={() => setError('')}>{error}</AlertBanner>}

      <div className="grid lg:grid-cols-12 gap-4 min-h-[620px]">
        {/* Sessions Sidebar */}
        <div className="lg:col-span-3 card p-4 flex flex-col">
          <button onClick={startNewChat} className="btn-primary w-full py-2 text-xs mb-4">
            <Plus className="h-3.5 w-3.5" /> New Conversation
          </button>
          <p className="label">Chat History</p>
          <div className="flex-1 overflow-y-auto space-y-1 max-h-[460px]">
            {sessions.length === 0 ? (
              <p className="text-xs text-slate-400 py-4 text-center">No past chats yet.</p>
            ) : (
              sessions.map((s) => (
                <div
                  key={s.id}
                  onClick={() => selectSession(s.id)}
                  className={`group flex items-center justify-between gap-2 rounded-xl px-3 py-2 text-xs cursor-pointer transition ${
                    activeSessionId === s.id
                      ? 'bg-navy-900 text-white dark:bg-blue-600'
                      : 'text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
                  }`}
                >
                  <span className="truncate">{s.title}</span>
                  <button
                    onClick={(e) => deleteSession(s.id, e)}
                    className="opacity-0 group-hover:opacity-100 hover:text-red-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 dark:border-slate-800 text-[11px] text-slate-400 flex items-start gap-1.5">
            <ShieldCheck className="h-4 w-4 text-emerald-500 shrink-0 mt-0.5" />
            <span>Only your calculated summary is shared — never secrets, tokens, or raw bank statements.</span>
          </div>
        </div>

        {/* Chat Area */}
        <div className="lg:col-span-9 card flex flex-col overflow-hidden">
          <div className="flex-1 overflow-y-auto p-5 space-y-4 max-h-[500px]">
            {messages.length === 0 && (
              <div className="py-10 text-center space-y-6">
                <div className="h-14 w-14 rounded-2xl bg-gradient-to-br from-navy-900 to-emerald-500 text-white flex items-center justify-center mx-auto shadow-md">
                  <Bot className="h-7 w-7" />
                </div>
                <div>
                  <h3 className="text-lg font-bold">How can I help with your finances today?</h3>
                  <p className="text-sm text-slate-500 mt-1 max-w-md mx-auto">
                    Every answer uses live calculations from your CashBuddy database.
                  </p>
                </div>
                <div className="grid sm:grid-cols-2 gap-2.5 max-w-2xl mx-auto">
                  {SUGGESTED.map((q) => (
                    <button
                      key={q}
                      onClick={() => sendMessage(q)}
                      className="text-left rounded-xl border border-slate-200 dark:border-slate-700 px-3.5 py-2.5 text-xs font-medium text-slate-700 dark:text-slate-300 hover:border-blue-500 hover:bg-blue-50/50 dark:hover:bg-slate-800 transition"
                    >
                      {q}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m) => (
              <div key={m.id} className={`flex items-start gap-3 ${m.role === 'user' ? 'justify-end' : ''}`}>
                {m.role === 'assistant' && (
                  <div className="h-8 w-8 rounded-xl bg-navy-900 dark:bg-blue-600 text-white flex items-center justify-center shrink-0">
                    <Bot className="h-4 w-4" />
                  </div>
                )}
                <div
                  className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm space-y-1 ${
                    m.role === 'user'
                      ? 'bg-navy-900 text-white dark:bg-blue-600'
                      : 'bg-slate-100 dark:bg-slate-800 text-slate-900 dark:text-slate-100'
                  }`}
                >
                  {renderFormattedText(m.content)}
                  {m.provider && (
                    <p className="text-[10px] opacity-55 pt-1">Source: {m.provider}</p>
                  )}
                </div>
                {m.role === 'user' && (
                  <div className="h-8 w-8 rounded-xl bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300 flex items-center justify-center shrink-0">
                    <User className="h-4 w-4" />
                  </div>
                )}
              </div>
            ))}

            {sending && (
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Loader2 className="h-4 w-4 animate-spin text-blue-600" /> Querying your verified financial metrics...
              </div>
            )}
            <div ref={endRef} />
          </div>

          <form
            onSubmit={(e) => { e.preventDefault(); sendMessage() }}
            className="p-4 border-t border-slate-100 dark:border-slate-800 flex items-center gap-2.5"
          >
            <input
              className="input flex-1"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about spending, budgets, affordability, subscriptions, or forecasts..."
              disabled={sending}
            />
            <button type="submit" disabled={sending || !input.trim()} className="btn-primary px-4 py-2.5">
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  )
}
