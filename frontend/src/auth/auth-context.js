import { createContext } from 'react'

/**
 * status: 'loading' (checking the session), 'authenticated', 'unauthenticated', 'error'
 * Tests provide a fake value to this context directly.
 */
export const AuthContext = createContext(null)
