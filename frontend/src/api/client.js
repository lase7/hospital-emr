import axios from 'axios'

/**
 * Base URL of the FastAPI backend. Override with VITE_API_URL in .env
 * (see .env.example) when pointing at a non-default host — e.g. the deployed
 * Render URL in production. Defaults to the local FastAPI dev server.
 */
export const API_BASE_URL =
  import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

const TOKEN_KEY = 'emr.access_token'

export function getToken() {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token) {
  localStorage.setItem(TOKEN_KEY, token)
}

export function clearToken() {
  localStorage.removeItem(TOKEN_KEY)
}

/**
 * Derive the WebSocket origin from the REST base URL.
 *
 * `https://` -> `wss://` and `http://` -> `ws://`, so the same `VITE_API_URL`
 * drives both transports (secure sockets in production, plain in local dev).
 */
export function websocketBaseUrl() {
  return API_BASE_URL.replace(/\/+$/, '').replace(/^http/i, 'ws')
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { Accept: 'application/json' },
})

// Attach the bearer token to every outgoing request.
api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Global 401 handling: drop the stale token and bounce to the login screen.
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      clearToken()
      if (window.location.pathname !== '/login') {
        window.location.assign('/login')
      }
    }
    return Promise.reject(error)
  },
)

/** Turn an axios error into a friendly, user-presentable string. */
export function getErrorMessage(error) {
  const detail = error?.response?.data?.detail
  if (Array.isArray(detail)) {
    // FastAPI validation errors arrive as a list of {msg, loc} objects.
    return detail.map((item) => item.msg).join(', ')
  }
  if (typeof detail === 'string') return detail
  if (error?.message === 'Network Error') {
    return `Cannot reach the EMR API at ${API_BASE_URL}. Is the backend running?`
  }
  return error?.message || 'Something went wrong. Please try again.'
}

export default api
