import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { canOpen } from '@/auth/roles'
import { fakeAuth, renderApp } from '@/test/utils'

vi.mock('@/api/complaints', () => ({
  listComplaints: vi.fn().mockResolvedValue({ items: [], total: 0 }),
}))

describe('the page remembered at sign-in', () => {
  it.each([
    ['citizen', '/staff', false],
    ['citizen', '/admin/users', false],
    ['citizen', '/forbidden', false],
    ['citizen', '/citizen/new', true],
    ['admin', '/staff/reviews/3', true],
    ['officer', '/notifications', true],
  ])('%s may reopen %s: %s', (role, path, expected) => {
    expect(canOpen(role, path)).toBe(expected)
  })

  it('sends a citizen home, not to the page a staff member left', async () => {
    const login = vi.fn().mockResolvedValue({ id: 1, email: 'c@example.test', role: 'citizen' })
    const router = renderApp(
      { pathname: '/login', state: { from: '/staff/reviews' } },
      fakeAuth(null, { login }),
    )
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText('Email address'), 'c@example.test')
    await user.type(screen.getByLabelText('Password'), 'correct-horse-battery')
    const seen = []
    router.subscribe((state) => seen.push(state.location.pathname))
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    await waitFor(() => expect(seen).toContain('/citizen'))
    expect(seen).not.toContain('/staff/reviews')
  })
})

describe('the sidebar', () => {
  it.each(['citizen', 'staff', 'officer', 'admin'])('closes and opens for %s', async (role) => {
    window.localStorage.clear()
    renderApp('/notifications', fakeAuth(role))
    const user = userEvent.setup()
    await user.click(await screen.findByRole('button', { name: 'Close sidebar' }))
    expect(screen.getByRole('button', { name: 'Open sidebar' })).toHaveAttribute(
      'aria-expanded',
      'false',
    )
    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Open sidebar' }))
    expect(screen.getByRole('button', { name: 'Close sidebar' })).toBeInTheDocument()
  })
})
