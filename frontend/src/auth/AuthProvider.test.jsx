import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { AxiosError } from 'axios'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import * as authApi from '@/api/auth'
import { apiClient } from '@/api/client'
import { ApiError } from '@/api/errors'

import { AuthProvider } from './AuthProvider'
import { useAuth } from './useAuth'

vi.mock('@/api/auth', () => ({
  fetchCurrentUser: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  register: vi.fn(),
  resetPassword: vi.fn(),
}))

const originalAdapter = apiClient.defaults.adapter

function Probe() {
  const { user, status, sessionExpired, login, logout, retry } = useAuth()
  return (
    <div>
      <p data-testid="status">{status}</p>
      <p data-testid="user">{user ? user.email : 'none'}</p>
      <p data-testid="expired">{String(sessionExpired)}</p>
      <button onClick={() => login({ email: 'a@example.test', password: 'secret-pass' })}>
        login
      </button>
      <button onClick={logout}>logout</button>
      <button onClick={retry}>retry</button>
      <button onClick={() => apiClient.get('/complaints').catch(() => {})}>call api</button>
    </div>
  )
}

const renderProvider = () =>
  render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  )

const citizen = { id: 1, email: 'citizen@example.test', role: 'citizen', department_id: null }
const status = () => screen.getByTestId('status').textContent

beforeEach(() => vi.resetAllMocks())
afterEach(() => {
  apiClient.defaults.adapter = originalAdapter
})

describe('AuthProvider', () => {
  it('starts in loading, then signs the user in from an existing session', async () => {
    authApi.fetchCurrentUser.mockResolvedValue(citizen)
    renderProvider()
    expect(status()).toBe('loading')
    await waitFor(() => expect(status()).toBe('authenticated'))
    expect(screen.getByTestId('user')).toHaveTextContent('citizen@example.test')
  })

  it('treats a 401 on startup as signed out', async () => {
    authApi.fetchCurrentUser.mockRejectedValue(new ApiError({ status: 401 }))
    renderProvider()
    await waitFor(() => expect(status()).toBe('unauthenticated'))
    expect(screen.getByTestId('expired')).toHaveTextContent('false')
  })

  it('reports server trouble as an error, not as signed out, and can retry', async () => {
    authApi.fetchCurrentUser.mockRejectedValueOnce(new ApiError({ code: 'network_error' }))
    renderProvider()
    await waitFor(() => expect(status()).toBe('error'))

    authApi.fetchCurrentUser.mockResolvedValue(citizen)
    await userEvent.click(screen.getByText('retry'))
    await waitFor(() => expect(status()).toBe('authenticated'))
  })

  it('logs in and out', async () => {
    authApi.fetchCurrentUser.mockRejectedValue(new ApiError({ status: 401 }))
    authApi.login.mockResolvedValue(citizen)
    authApi.logout.mockResolvedValue()
    renderProvider()
    await waitFor(() => expect(status()).toBe('unauthenticated'))

    await userEvent.click(screen.getByText('login'))
    await waitFor(() => expect(status()).toBe('authenticated'))
    expect(authApi.login).toHaveBeenCalledWith({ email: 'a@example.test', password: 'secret-pass' })

    await userEvent.click(screen.getByText('logout'))
    await waitFor(() => expect(status()).toBe('unauthenticated'))
    expect(screen.getByTestId('user')).toHaveTextContent('none')
  })

  it('signs out locally even if the sign out request fails', async () => {
    authApi.fetchCurrentUser.mockResolvedValue(citizen)
    authApi.logout.mockRejectedValue(new ApiError({ code: 'network_error' }))
    renderProvider()
    await waitFor(() => expect(status()).toBe('authenticated'))
    await userEvent.click(screen.getByText('logout'))
    await waitFor(() => expect(status()).toBe('unauthenticated'))
  })

  it('ends the session when any later request is rejected with a 401', async () => {
    authApi.fetchCurrentUser.mockResolvedValue(citizen)
    renderProvider()
    await waitFor(() => expect(status()).toBe('authenticated'))

    apiClient.defaults.adapter = async (config) => {
      const response = { data: {}, status: 401, statusText: '', headers: {}, config, request: {} }
      throw new AxiosError('unauthorized', 'ERR_BAD_REQUEST', config, {}, response)
    }
    await userEvent.click(screen.getByText('call api'))

    await waitFor(() => expect(status()).toBe('unauthenticated'))
    expect(screen.getByTestId('expired')).toHaveTextContent('true')
    expect(screen.getByTestId('user')).toHaveTextContent('none')
  })
})
