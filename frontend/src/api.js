export const API_BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')

async function request(path, { method = 'GET', body, form } = {}) {
  const opts = { method, headers: {} }
  if (form) opts.body = form
  else if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  let res
  try {
    res = await fetch(`${API_BASE}${path}`, opts)
  } catch {
    throw new Error(`Can't reach the API at ${API_BASE}. Is the backend running?`)
  }
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    const detail = data?.detail
    throw new Error(typeof detail === 'string' ? detail : detail ? JSON.stringify(detail) : `HTTP ${res.status}`)
  }
  return data
}

export const api = {
  health: () => request('/api/health'),
  authStatus: () => request('/api/auth/status'),
  tiktokLoginUrl: `${API_BASE}/api/auth/tiktok/login`,

  // Radar
  scan: (niche_tag, platform) => request('/api/radar/scan', { method: 'POST', body: { niche_tag, platform } }),
  scanStatus: (jobId) => request(`/api/radar/scan/${jobId}`),
  benchmarks: (params = {}) => {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== '' && v !== null))
    return request(`/api/radar/benchmarks?${q}`)
  },
  benchmark: (id) => request(`/api/radar/benchmarks/${id}`),
  reaudit: (id) => request(`/api/radar/benchmarks/${id}/audit`, { method: 'POST' }),
  deleteBenchmark: (id) => request(`/api/radar/benchmarks/${id}`, { method: 'DELETE' }),

  // Studio
  generate: (form) => request('/api/studio/generate', { method: 'POST', form }),

  // Queue
  queue: (status) => request(`/api/queue${status ? `?status=${status}` : ''}`),
  patchQueue: (id, body) => request(`/api/queue/${id}`, { method: 'PATCH', body }),
  deleteQueue: (id) => request(`/api/queue/${id}`, { method: 'DELETE' }),
  publish: (id, target) => request(`/api/queue/${id}/publish`, { method: 'POST', body: { target } }),
  syncAnalytics: (id) => request(`/api/queue/${id}/sync-analytics`, { method: 'POST' }),
  analytics: (id) => request(`/api/queue/${id}/analytics`),
}

export const fmt = (n) =>
  n == null ? '–' : Intl.NumberFormat('en', { notation: 'compact', maximumFractionDigits: 1 }).format(n)

export const isVideoUrl = (u = '') => /\.(mp4|mov|webm|m4v)(\?|$)/i.test(u)

// The API returns UTC; SQLite in dev drops the offset, so treat naive timestamps as UTC.
export const parseDate = (s) => (s ? new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`) : null)

export const toLocalInput = (s) => {
  const d = parseDate(s)
  if (!d) return ''
  const off = d.getTimezoneOffset() * 60000
  return new Date(d - off).toISOString().slice(0, 16)
}

export const copyText = (t) => navigator.clipboard?.writeText(t)
