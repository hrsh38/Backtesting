import axios from 'axios'

const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export const api = axios.create({ baseURL })

const TOKEN_KEY = 'backtest_token'
export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

api.interceptors.request.use((config) => {
  const t = getToken()
  if (t) config.headers.Authorization = `Bearer ${t}`
  return config
})

// On 401, broadcast so AuthContext can clear the session and redirect to login.
api.interceptors.response.use(
  (r) => r,
  (err) => {
    if (err?.response?.status === 401) {
      window.dispatchEvent(new Event('auth:unauthorized'))
    }
    return Promise.reject(err)
  },
)

// --- Endpoint helpers -------------------------------------------------------
export const login = (username, password) =>
  api.post('/auth/login', { username, password })
export const listRuns = () => api.get('/backtests')
export const createRun = (parentRunId) =>
  api.post('/backtests', parentRunId ? { parent_run_id: parentRunId } : {})
export const getRun = (id) => api.get(`/backtests/${id}`)
export const getRunStatus = (id) => api.get(`/backtests/${id}/status`)
export const deleteRun = (id) => api.delete(`/backtests/${id}`)
export const sendChat = (id, message, context) =>
  api.post(`/backtests/${id}/chat`, { message, context })
export const runBacktest = (id) => api.post(`/backtests/${id}/run`)

export const errMessage = (e) =>
  e?.response?.data?.detail || e?.message || 'Something went wrong'
