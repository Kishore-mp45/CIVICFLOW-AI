import { render } from '@testing-library/react'
import { vi } from 'vitest'
import { RouterProvider, createMemoryRouter } from 'react-router-dom'

import { AuthContext } from '@/auth/auth-context'
import { routes } from '@/routes'

/** A fake auth value. Pass a role to be signed in as that role, or null for signed out. */
export function fakeAuth(role, overrides = {}) {
  const user = role
    ? { id: 1, email: `${role}@example.test`, role, department_id: role === 'officer' ? 7 : null }
    : null
  return {
    user,
    status: user ? 'authenticated' : 'unauthenticated',
    error: null,
    sessionExpired: false,
    login: vi.fn(),
    logout: vi.fn(),
    retry: vi.fn(),
    ...overrides,
  }
}

/** Renders the real route table at `entry` (a path, or { pathname, state }). */
export function renderApp(entry, auth) {
  const router = createMemoryRouter(routes, { initialEntries: [entry] })
  render(
    <AuthContext.Provider value={auth}>
      <RouterProvider router={router} />
    </AuthContext.Provider>,
  )
  return router
}
