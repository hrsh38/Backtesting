export function relativeTime(iso) {
  if (!iso) return ''
  const then = new Date(iso).getTime()
  const secs = Math.max(1, Math.floor((Date.now() - then) / 1000))
  const units = [
    ['year', 31536000],
    ['month', 2592000],
    ['day', 86400],
    ['hour', 3600],
    ['minute', 60],
    ['second', 1],
  ]
  for (const [name, size] of units) {
    const v = Math.floor(secs / size)
    if (v >= 1) return `${v} ${name}${v > 1 ? 's' : ''} ago`
  }
  return 'just now'
}

export function fmtUsd(n) {
  if (n === null || n === undefined) return '—'
  return n.toLocaleString('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 })
}

export function fmtPct(n, digits = 2) {
  if (n === null || n === undefined) return '—'
  const sign = n > 0 ? '+' : ''
  return `${sign}${Number(n).toFixed(digits)}%`
}

export function fmtNum(n, digits = 2) {
  if (n === null || n === undefined) return '—'
  return Number(n).toFixed(digits)
}

export function fmtDateTime(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  return d.toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

// Tailwind text color for a signed number (green up / red down / slate flat).
export function signColor(n) {
  if (n === null || n === undefined || n === 0) return 'text-slate-600'
  return n > 0 ? 'text-emerald-600' : 'text-red-600'
}
