import { Navigate } from 'react-router-dom'

import { homePathFor } from '@/auth/roles'
import { useAuth } from '@/auth/useAuth'
import { LoadingState } from '@/components/common/states'

/** The start page: signed-in users go to their portal, everyone else to sign in. */
export function RootRedirect() {
  const { user, status } = useAuth()
  if (status === 'loading') return <LoadingState label="Checking your session" />
  return <Navigate to={user ? homePathFor(user.role) : '/login'} replace />
}
