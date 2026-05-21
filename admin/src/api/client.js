/**
 * Axios instance with JWT auth interceptor.
 * Token is stored in localStorage under "admin_token".
 */
import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' },
})

// Attach token to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('admin_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// Redirect to login on 401
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('admin_token')
      window.location.href = '/login'
    }
    return Promise.reject(err)
  }
)

export default api

// ── Auth ─────────────────────────────────────────────────────────────────────

export const login = async (username, password) => {
  const form = new URLSearchParams({ username, password })
  const res = await api.post('/auth/login', form, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  })
  return res.data // { access_token, token_type }
}

// ── Stats ─────────────────────────────────────────────────────────────────────

export const fetchStats = () => api.get('/admin/stats').then((r) => r.data)

// ── Users ─────────────────────────────────────────────────────────────────────

export const fetchUsers = (params) =>
  api.get('/admin/users', { params }).then((r) => r.data)

export const fetchUser = (id) =>
  api.get(`/admin/users/${id}`).then((r) => r.data)

export const updateUser = (id, data) =>
  api.patch(`/admin/users/${id}`, data).then((r) => r.data)

// ── Stores ────────────────────────────────────────────────────────────────────

export const fetchStores = (params) =>
  api.get('/admin/stores', { params }).then((r) => r.data)

export const deleteStore = (id) => api.delete(`/admin/stores/${id}`)

// ── Audits ────────────────────────────────────────────────────────────────────

export const fetchAudits = (params) =>
  api.get('/admin/audits', { params }).then((r) => r.data)

// ── Subscriptions ─────────────────────────────────────────────────────────────

export const fetchSubscriptions = (params) =>
  api.get('/admin/subscriptions', { params }).then((r) => r.data)
