export function formatINR(value, { decimals = 0, showSign = false } = {}) {
  const num = Number(value ?? 0)
  if (Number.isNaN(num)) return '₹0'
  const abs = Math.abs(num)
  const formatted = new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(abs)
  if (num < 0) return `-${formatted}`
  if (showSign && num > 0) return `+${formatted}`
  return formatted
}

export function formatDate(value) {
  if (!value) return '—'
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return String(value)
  return d.toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' })
}

export function formatDateLong(d = new Date()) {
  return d.toLocaleDateString('en-IN', {
    weekday: 'long',
    day: 'numeric',
    month: 'long',
    year: 'numeric',
  })
}

export function extractErrorMessage(err, fallback = 'Something went wrong. Please try again.') {
  const data = err?.response?.data
  if (!data) return err?.message || fallback
  if (typeof data.detail === 'string') return data.detail
  if (Array.isArray(data.errors) && data.errors.length > 0) {
    return data.errors.map((e) => (e.field ? `${e.field}: ${e.message}` : e.message)).join(', ')
  }
  return fallback
}

export function todayISO() {
  const d = new Date()
  return d.toISOString().slice(0, 10)
}
