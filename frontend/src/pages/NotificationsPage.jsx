import { useEffect, useState } from 'react'
import { Bell, CheckCheck, Trash2 } from 'lucide-react'
import { AlertBanner, Badge, EmptyState, PageHeader, Spinner } from '../components/UI'
import api from '../services/api'
import { formatDate } from '../utils/format'

export default function NotificationsPage() {
  const [data, setData] = useState({ unread_count: 0, items: [] })
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    try {
      const res = await api.get('/notifications')
      setData(res.data)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const markRead = async (id) => {
    await api.post(`/notifications/${id}/read`)
    load()
  }

  const markAllRead = async () => {
    await api.post('/notifications/read-all')
    load()
  }

  const del = async (id) => {
    await api.delete(`/notifications/${id}`)
    load()
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Notifications"
        subtitle={`${data.unread_count} unread alert(s)`}
        actions={
          data.unread_count > 0 && (
            <button onClick={markAllRead} className="btn-secondary">
              <CheckCheck className="h-4 w-4" /> Mark all as read
            </button>
          )
        }
      />

      <AlertBanner type="info">
        In-app alerts are active for budgets, upcoming subscriptions, low balance, and savings goal progress. Email/push notifications are only delivered once the corresponding backend provider credentials are configured.
      </AlertBanner>

      {loading ? (
        <Spinner />
      ) : data.items.length === 0 ? (
        <EmptyState
          icon={Bell}
          title="You're all caught up"
          description="Alerts for budget thresholds, upcoming bills, low balance, and goal milestones will appear here."
        />
      ) : (
        <div className="space-y-2.5">
          {data.items.map((n) => (
            <div
              key={n.id}
              className={`card p-4 flex items-start justify-between gap-4 transition ${!n.is_read ? 'border-l-4 border-l-blue-600 bg-blue-50/20 dark:bg-blue-950/10' : 'opacity-80'}`}
            >
              <div className="space-y-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <p className="text-sm font-bold text-slate-900 dark:text-white">{n.title}</p>
                  <Badge variant={n.severity === 'critical' ? 'red' : n.severity === 'warning' ? 'amber' : n.severity === 'success' ? 'green' : 'blue'}>
                    {n.severity}
                  </Badge>
                  {!n.is_read && <span className="h-2 w-2 rounded-full bg-blue-600" />}
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-400">{n.message}</p>
                <p className="text-[11px] text-slate-400">{formatDate(n.created_at)}</p>
              </div>
              <div className="flex items-center gap-1 shrink-0">
                {!n.is_read && (
                  <button onClick={() => markRead(n.id)} className="text-xs font-semibold text-blue-600 hover:underline px-2 py-1">
                    Mark read
                  </button>
                )}
                <button onClick={() => del(n.id)} className="p-1.5 text-slate-400 hover:text-red-500 rounded-lg">
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
