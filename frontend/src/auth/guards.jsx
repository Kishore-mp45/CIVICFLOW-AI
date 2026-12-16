import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { ErrorState, LoadingState } from '@/components/common/states'

import { homePathFor } from './roles'
import { useAuth } from './useAuth'

/**
 * These guards decide what to *show*. They are a convenience, not security:
 * the server checks permissions on every request.
 */

/** Signed-in users only. Others go to the sign in page and return here afterwards. */
export function RequireAuth() {
  const { user, status, error, retry } = useAuth()
  const location = useLocation()

  if (status === 'loading') return <LoadingState label="Checking your session" />
  if (status === 'error') {
    return (
      <div className="mx-auto max-w-xl p-6">
        <ErrorState title="Your session could not be checked" error={error} onRetry={retry} />
      </div>
    )
  }
  if (!user) {
    const from = `${location.pathname}${location.search}`
    return <Navigate to="/login" replace state={{ from }} />
  }
  return <Outlet />
}

/** Only the listed roles may continue. Everyone else sees the "no access" page. */
export function RequireRole({ allow }) {
  const { user } = useAuth()
  if (!user || !allow.includes(user.role)) return <Navigate to="/forbidden" replace />
  return <Outlet />
}

/** Sign in and register pages are for signed-out people; send others to their home. */
export function RedirectIfAuthenticated() {
  const { user, status } = useAuth()
  if (status === 'loading') return <LoadingState label="Checking your session" />
  if (user) return <Navigate to={homePathFor(user.role)} replace />
  return <Outlet />
}
