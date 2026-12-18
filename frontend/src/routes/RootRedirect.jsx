import { Suspense, lazy } from 'react'
import { Navigate } from 'react-router-dom'

import { homePathFor } from '@/auth/roles'
import { useAuth } from '@/auth/useAuth'
import { LoadingState } from '@/components/common/states'

// Design v4. To go back to v3, import '@/features/landing/LandingPage' here instead.
const LandingPage = lazy(() => import('@/features/landing/LandingPageV4'))

/** The start page: signed-in users go to their portal, everyone else sees the landing page. */
export function RootRedirect() {
  const { user, status } = useAuth()
  if (status === 'loading') return <LoadingState label="Checking your session" />
  if (user) return <Navigate to={homePathFor(user.role)} replace />
  return (
    <Suspense fallback={<LoadingState label="Loading" />}>
      <LandingPage />
    </Suspense>
  )
}
