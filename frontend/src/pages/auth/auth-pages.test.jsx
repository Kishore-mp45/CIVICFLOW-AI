import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as authApi from '@/api/auth'
import { ApiError } from '@/api/errors'
import { fakeAuth, renderApp } from '@/test/utils'

vi.mock('@/api/auth', () => ({
  fetchCurrentUser: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  register: vi.fn(),
  resetPassword: vi.fn(),
}))

beforeEach(() => vi.resetAllMocks())

const type = (label, text) =>
  text ? userEvent.type(screen.getByLabelText(label), text) : Promise.resolve()
const press = (name) => userEvent.click(screen.getByRole('button', { name }))
const waitForForm = (title) => screen.findByRole('heading', { level: 1, name: title })

describe('sign in', () => {
  it('signs in and opens the portal for the role', async () => {
    const auth = fakeAuth(null, { login: vi.fn().mockResolvedValue({ role: 'staff' }) })
    const router = renderApp('/login', auth)
    await waitForForm('Sign in')

    await type('Email address', ' staff@example.test ')
    await type('Password', 'correct-horse')
    await press('Sign in')

    await waitFor(() => expect(router.state.location.pathname).toBe('/staff'))
    expect(auth.login).toHaveBeenCalledWith({
      email: 'staff@example.test',
      password: 'correct-horse',
    })
  })

  it('returns to the page the user wanted', async () => {
    const auth = fakeAuth(null, { login: vi.fn().mockResolvedValue({ role: 'admin' }) })
    const router = renderApp({ pathname: '/login', state: { from: '/staff' } }, auth)
    await waitForForm('Sign in')
    await type('Email address', 'admin@example.test')
    await type('Password', 'secret-pass')
    await press('Sign in')
    await waitFor(() => expect(router.state.location.pathname).toBe('/staff'))
  })

  it('ignores a return address that leaves the app', async () => {
    const auth = fakeAuth(null, { login: vi.fn().mockResolvedValue({ role: 'citizen' }) })
    const router = renderApp({ pathname: '/login', state: { from: '//evil.example/steal' } }, auth)
    await waitForForm('Sign in')
    await type('Email address', 'c@example.test')
    await type('Password', 'secret-pass')
    await press('Sign in')
    await waitFor(() => expect(router.state.location.pathname).toBe('/citizen'))
  })

  it('explains empty fields and moves focus to the first one', async () => {
    const auth = fakeAuth(null)
    renderApp('/login', auth)
    await waitForForm('Sign in')
    await press('Sign in')

    expect(await screen.findByText('Enter your email address.')).toBeInTheDocument()
    expect(screen.getByText('Enter your password.')).toBeInTheDocument()
    expect(screen.getByLabelText('Email address')).toHaveFocus()
    expect(screen.getByLabelText('Email address')).toHaveAttribute('aria-invalid', 'true')
    expect(auth.login).not.toHaveBeenCalled()
  })

  it('rejects a badly formed email before sending anything', async () => {
    const auth = fakeAuth(null)
    renderApp('/login', auth)
    await waitForForm('Sign in')
    await type('Email address', 'not-an-email')
    await type('Password', 'secret-pass')
    await press('Sign in')
    expect(await screen.findByText(/valid email address/i)).toBeInTheDocument()
    expect(auth.login).not.toHaveBeenCalled()
  })

  it('says so when the email or password is wrong', async () => {
    const auth = fakeAuth(null, {
      login: vi.fn().mockRejectedValue(new ApiError({ status: 401, code: 'http_401' })),
    })
    renderApp('/login', auth)
    await waitForForm('Sign in')
    await type('Email address', 'a@example.test')
    await type('Password', 'wrong-password')
    await press('Sign in')
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The email or password is not correct.',
    )
  })

  it("shows the server's message for other failures", async () => {
    const auth = fakeAuth(null, {
      login: vi.fn().mockRejectedValue(
        new ApiError({
          status: 429,
          code: 'rate_limited',
          message: 'Too many attempts. Wait a few minutes.',
        }),
      ),
    })
    renderApp('/login', auth)
    await waitForForm('Sign in')
    await type('Email address', 'a@example.test')
    await type('Password', 'secret-pass')
    await press('Sign in')
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Too many attempts. Wait a few minutes.',
    )
  })

  it('tells users when their session ended', async () => {
    renderApp('/login', fakeAuth(null, { sessionExpired: true }))
    expect(await screen.findByText(/your session ended/i)).toBeInTheDocument()
  })

  it('shows a notice passed from another page', async () => {
    renderApp(
      { pathname: '/login', state: { notice: 'Your account was created.' } },
      fakeAuth(null),
    )
    expect(await screen.findByText('Your account was created.')).toBeInTheDocument()
  })

  it('disables the button while signing in', async () => {
    let finish
    const auth = fakeAuth(null, {
      login: vi.fn(() => new Promise((resolve) => (finish = resolve))),
    })
    renderApp('/login', auth)
    await waitForForm('Sign in')
    await type('Email address', 'a@example.test')
    await type('Password', 'secret-pass')
    await press('Sign in')
    expect(await screen.findByRole('button', { name: /signing in/i })).toBeDisabled()
    finish({ role: 'citizen' })
  })
})

describe('register', () => {
  async function fillRegister({
    email = 'new@example.test',
    password = 'long-enough-1',
    confirm = password,
  } = {}) {
    await waitForForm('Create a citizen account')
    await type('Email address', email)
    await type('Password', password)
    await type('Confirm password', confirm)
  }

  it('creates the account and sends the user to sign in', async () => {
    authApi.register.mockResolvedValue({ id: 5 })
    const router = renderApp('/register', fakeAuth(null))
    await fillRegister()
    await press('Create account')

    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    expect(authApi.register).toHaveBeenCalledWith({
      email: 'new@example.test',
      password: 'long-enough-1',
    })
    expect(await screen.findByText(/your account was created/i)).toBeInTheDocument()
  })

  it('catches a short password and a mismatch', async () => {
    renderApp('/register', fakeAuth(null))
    await fillRegister({ password: 'short', confirm: 'different' })
    await press('Create account')
    expect(await screen.findByText('Use at least 8 characters.')).toBeInTheDocument()
    expect(screen.getByText('The two passwords do not match.')).toBeInTheDocument()
    expect(authApi.register).not.toHaveBeenCalled()
  })

  it('shows the server message next to the email field', async () => {
    authApi.register.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'validation_error',
        message: 'Fix the form.',
        fields: { email: 'This email is already registered.' },
      }),
    )
    renderApp('/register', fakeAuth(null))
    await fillRegister()
    await press('Create account')
    expect(await screen.findByText('This email is already registered.')).toBeInTheDocument()
    expect(screen.getByLabelText('Email address')).toHaveAttribute('aria-invalid', 'true')
  })
})

describe('password reset', () => {
  async function fillReset({
    code = 'ABC-123',
    password = 'brand-new-pass',
    confirm = password,
  } = {}) {
    await waitForForm('Set a new password')
    await type('Reset code', code)
    await type('New password', password)
    await type('Confirm new password', confirm)
  }

  it('sets the new password and sends the user to sign in', async () => {
    authApi.resetPassword.mockResolvedValue()
    const router = renderApp('/password-reset', fakeAuth(null))
    await fillReset({ code: ' ABC-123 ' })
    await press('Save new password')

    await waitFor(() => expect(router.state.location.pathname).toBe('/login'))
    expect(authApi.resetPassword).toHaveBeenCalledWith({
      code: 'ABC-123',
      newPassword: 'brand-new-pass',
    })
    expect(await screen.findByText(/password was changed/i)).toBeInTheDocument()
  })

  it('requires the code', async () => {
    renderApp('/password-reset', fakeAuth(null))
    await fillReset({ code: '' })
    await press('Save new password')
    expect(await screen.findByText('Enter the reset code you were given.')).toBeInTheDocument()
    expect(authApi.resetPassword).not.toHaveBeenCalled()
  })

  it('shows a rejected code', async () => {
    authApi.resetPassword.mockRejectedValue(
      new ApiError({
        status: 400,
        code: 'invalid_code',
        message: 'This code is not valid or has expired.',
      }),
    )
    renderApp('/password-reset', fakeAuth(null))
    await fillReset()
    await press('Save new password')
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This code is not valid or has expired.',
    )
  })

  it("maps the server's new_password error onto the password field", async () => {
    authApi.resetPassword.mockRejectedValue(
      new ApiError({
        status: 422,
        code: 'validation_error',
        fields: { new_password: 'This password is too common.' },
      }),
    )
    renderApp('/password-reset', fakeAuth(null))
    await fillReset()
    await press('Save new password')
    expect(await screen.findByText('This password is too common.')).toBeInTheDocument()
    expect(screen.getByLabelText('New password')).toHaveAttribute('aria-invalid', 'true')
  })
})
