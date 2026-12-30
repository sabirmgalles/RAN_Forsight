// Created By Sabir MGALLES
let token = null
try { token = sessionStorage.getItem('ns_token') } catch {}

export const auth = {
  get token() { return token },
  set(t) { token = t; try { t ? sessionStorage.setItem('ns_token', t) : sessionStorage.removeItem('ns_token') } catch {} },
}

async function req(path, opts = {}) {
  const headers = { ...(opts.headers || {}) }
  if (token) headers.Authorization = `Bearer ${token}`
  const r = await fetch(path, { ...opts, headers })
  if (!r.ok) {
    const e = new Error(r.status === 401 ? 'Non authentifié' : `Erreur ${r.status}`)
    e.status = r.status
    throw e
  }
  return r.json()
}

export const api = {
  topology: () => req('/api/topology'),
  timeline: (h = 48) => req(`/api/timeline?hours=${h}`),
  overview: () => req('/api/overview'),
  alarms: () => req('/api/alarms?limit=30'),
  cell: (id) => req(`/api/cells/${id}`),
  prediction: (id) => req(`/api/cells/${id}/prediction`),
  modelInfo: () => req('/api/model/info'),
  advance: (h = 1) => req(`/api/simulate/advance?hours=${h}`, { method: 'POST' }),
  login: (username, password) =>
    req('/api/auth/token', {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ username, password }),
    }),
}
