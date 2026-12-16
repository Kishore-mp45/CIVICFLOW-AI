import axios from 'axios'

import { toApiError } from './errors'

export const API_BASE_URL = '/api/v1'

/**
 * CSRF protection (decision AD-02): the browser holds an HttpOnly login cookie, and the
 * backend also sets a readable CSRF cookie. This client copies it into a header on every
 * request that changes data.
 * ASSUMPTION: the cookie and header names below are the frontend's proposal. Task P3-T07
 * (backend login) must use the same names, or change them here.
 */
export const CSRF_COOKIE_NAME = 'csrf_token'
export const CSRF_HEADER_NAME = 'X-CSRF-Token'

const SAFE_METHODS = new Set(['get', 'head', 'options'])

export function readCookie(name) {
  const prefix = `${encodeURIComponent(name)}=`
  const entry = document.cookie.split('; ').find((part) => part.startsWith(prefix))
  return entry ? decodeURIComponent(entry.slice(prefix.length)) : null
}

let unauthorizedHandler = null

/**
 * Registers the function called when a signed-in user's session is rejected (HTTP 401).
 * Requests that expect a 401, such as logging in, pass `skipUnauthorizedHandler: true`.
 */
export function setUnauthorizedHandler(handler) {
  unauthorizedHandler = handler
}

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  timeout: 20000,
  headers: { Accept: 'application/json' },
})

apiClient.interceptors.request.use((config) => {
  const method = (config.method || 'get').toLowerCase()
  if (!SAFE_METHODS.has(method)) {
    const token = readCookie(CSRF_COOKIE_NAME)
    if (token) config.headers.set(CSRF_HEADER_NAME, token)
  }
  return config
})

apiClient.interceptors.response.use(
  (response) => response,
  (error) => {
    const apiError = toApiError(error)
    if (apiError.status === 401 && !error.config?.skipUnauthorizedHandler && unauthorizedHandler) {
      unauthorizedHandler(apiError)
    }
    return Promise.reject(apiError)
  },
)
