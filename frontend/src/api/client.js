import axios from 'axios'

/**
 * Axios instance shared by the whole app.
 *
 * In development the Vite proxy forwards /api to the FastAPI server, so the
 * default base URL is a relative path and no CORS handling is needed.
 */
export const API_BASE = import.meta.env.VITE_API_URL || '/api'

export const TOKEN_KEY = 'cropdoc.token'

export const client = axios.create({
  baseURL: API_BASE,
  timeout: 120000, // model inference on CPU can legitimately take a while
})

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY)
  } catch {
    return null // private-browsing mode can throw
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token)
    else localStorage.removeItem(TOKEN_KEY)
  } catch {
    /* storage unavailable - the session simply will not persist */
  }
}

// Attach the bearer token to every request.
client.interceptors.request.use((config) => {
  const token = getToken()
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

/**
 * Turn any failure into a readable message.
 *
 * FastAPI returns `detail` as either a string or a list of validation errors,
 * and network failures have no response at all - all three are handled here so
 * screens never have to.
 */
export function readableError(error) {
  if (error?.code === 'ECONNABORTED') {
    return 'The request timed out. The server may be busy analysing another image - please try again.'
  }
  if (!error?.response) {
    return 'Cannot reach the server. Check that the backend is running on port 8000.'
  }

  const { status, data } = error.response

  if (data?.errors?.length) {
    return data.errors.map((e) => (e.field ? `${e.field}: ${e.message}` : e.message)).join('. ')
  }
  if (typeof data?.detail === 'string') return data.detail
  if (Array.isArray(data?.detail)) {
    return data.detail.map((d) => d.msg || JSON.stringify(d)).join('. ')
  }

  if (status === 401) return 'Your session has expired. Please sign in again.'
  if (status === 403) return 'You do not have permission to do that.'
  if (status === 404) return 'Not found.'
  if (status === 413) return 'That file is too large.'
  if (status === 415) return 'That file type is not supported. Upload a JPEG or PNG photo.'
  if (status === 503) return 'That feature is not available on the server right now.'
  return `Request failed (${status}).`
}

// Sign the user out automatically when the token stops being accepted.
let onUnauthorized = null
export function setUnauthorizedHandler(handler) {
  onUnauthorized = handler
}

client.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error?.response?.status
    // Only react to a rejected token, never to a failed login attempt.
    const isLoginAttempt = error?.config?.url?.includes('/auth/login')
    if (status === 401 && getToken() && !isLoginAttempt && onUnauthorized) {
      onUnauthorized()
    }
    return Promise.reject(error)
  },
)

export default client
