import { useCallback, useEffect, useMemo, useState } from 'react'

import * as authApi from '@/api/auth'
import { setUnauthorizedHandler } from '@/api/client'

import { AuthContext } from './auth-context'

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [status, setStatus] = useState('loading')
  const [error, setError] = useState(null)
  const [sessionExpired, setSessionExpired] = useState(false)

  const loadSession = useCallback(async () => {
    setStatus('loading')
    setError(null)
    try {
      setUser(await authApi.fetchCurrentUser())
      setStatus('authenticated')
    } catch (err) {
      if (err.status === 401) {
        setUser(null)
        setStatus('unauthenticated')
      } else {
        // Server or network trouble: do not pretend the user is signed out.
        setError(err)
        setStatus('error')
      }
    }
  }, [])

  useEffect(() => {
    // Checking the existing session once when the app starts is the intended use here.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadSession()
  }, [loadSession])

  // A 401 on any later request means the session ended while the user was working.
  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null)
      setStatus('unauthenticated')
      setSessionExpired(true)
    })
    return () => setUnauthorizedHandler(null)
  }, [])

  const login = useCallback(async (credentials) => {
    const signedIn = await authApi.login(credentials)
    setUser(signedIn)
    setStatus('authenticated')
    setSessionExpired(false)
    return signedIn
  }, [])

  const logout = useCallback(async () => {
    try {
      await authApi.logout()
    } catch {
      // The session may already be gone. Signing out locally is still correct.
    }
    setUser(null)
    setStatus('unauthenticated')
    setSessionExpired(false)
  }, [])

  const value = useMemo(
    () => ({ user, status, error, sessionExpired, login, logout, retry: loadSession }),
    [user, status, error, sessionExpired, login, logout, loadSession],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
