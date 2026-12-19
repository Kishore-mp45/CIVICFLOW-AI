import { CSRF_COOKIE_NAME, apiClient, readCookie } from './client'
import { ApiError } from './errors'

/*
 * Authentication endpoints (contract: IMPLEMENTATION_PLAN.md, Section 4.5).
 * These calls expect some 401 answers (wrong password, signed out), so they must not
 * trigger the "session expired" handling.
 */
const EXPECT_401 = { skipUnauthorizedHandler: true }

/**
 * Returns the signed-in user: { id, email, role, department_id }.
 * The server sets the readable CSRF cookie together with the login cookie, with the same
 * lifetime, and removes both at sign-out. Without it there is no session to ask about, so
 * the request is skipped: a visitor on a public page gets no failed request (and no red 401
 * in the browser console). The answer is the same "signed out" 401 the server would give.
 */
export async function fetchCurrentUser() {
  if (!readCookie(CSRF_COOKIE_NAME)) {
    throw new ApiError({ status: 401, code: 'not_authenticated', message: 'Not signed in.' })
  }
  const { data } = await apiClient.get('/auth/me', EXPECT_401)
  return data
}

export async function login({ email, password }) {
  const { data } = await apiClient.post('/auth/login', { email, password }, EXPECT_401)
  return data
}

export async function register({ email, password }) {
  const { data } = await apiClient.post('/auth/register', { email, password }, EXPECT_401)
  return data
}

export async function logout() {
  await apiClient.post('/auth/logout', null, EXPECT_401)
}

/** Uses the single-use code an Admin issues (see conflict C-03 in the implementation plan). */
export async function resetPassword({ code, newPassword }) {
  await apiClient.post('/auth/password-reset', { code, new_password: newPassword }, EXPECT_401)
}
