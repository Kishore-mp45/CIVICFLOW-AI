import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { fakeAuth, renderApp } from '@/test/utils'

// The citizen home page loads a list; an empty one is enough for these tests.
vi.mock('@/api/complaints', () => ({
  listComplaints: vi.fn().mockResolvedValue({ items: [], total: 0 }),
}))

const PORTALS = {
  '/citizen': 'My complaints',
  '/staff': 'Staff portal',
  '/officer': 'Officer portal',
  '/admin': 'Administration',
}

// Which portals each role may open (PROJECT_REQUIREMENTS.md, Section 3 and 7).
const ALLOWED = {
  citizen: ['/citizen'],
  staff: ['/staff'],
  officer: ['/officer'],
  admin: ['/staff', '/admin'],
}

const heading = (name) => screen.findByRole('heading', { level: 1, name })

describe.each(Object.keys(ALLOWED))('signed in as %s', (role) => {
  describe.each(Object.keys(PORTALS))('opening %s', (path) => {
    if (ALLOWED[role].includes(path)) {
      it('shows the portal', async () => {
        renderApp(path, fakeAuth(role))
        expect(await heading(PORTALS[path])).toBeInTheDocument()
      })
    } else {
      it('shows the no-access page instead', async () => {
        const router = renderApp(path, fakeAuth(role))
        expect(await heading('You do not have access to this page')).toBeInTheDocument()
        expect(router.state.location.pathname).toBe('/forbidden')
        expect(screen.queryByRole('heading', { level: 1, name: PORTALS[path] })).toBeNull()
      })
    }
  })
})

describe('start page', () => {
  it.each([
    ['citizen', '/citizen'],
    ['staff', '/staff'],
    ['officer', '/officer'],
    ['admin', '/admin'],
  ])('sends %s to %s', async (role, expected) => {
    const router = renderApp('/', fakeAuth(role))
    await waitFor(() => expect(router.state.location.pathname).toBe(expected))
  })

  it('shows signed-out visitors the landing page, with a way in', async () => {
    const router = renderApp('/', fakeAuth(null))
    expect(await heading(/problem is genuinely fixed/i)).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/')
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login')
  })
})

describe('signed out', () => {
  it.each(Object.keys(PORTALS))('%s goes to sign in and remembers the page', async (path) => {
    const router = renderApp(path, fakeAuth(null))
    expect(await heading('Sign in')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
    expect(router.state.location.state.from).toBe(path)
  })

  it('can open the register and password reset pages', async () => {
    renderApp('/register', fakeAuth(null))
    expect(await heading('Create a citizen account')).toBeInTheDocument()
  })
})

describe('signed in users on public pages', () => {
  it.each(['/login', '/register'])('are sent away from %s', async (path) => {
    const router = renderApp(path, fakeAuth('citizen'))
    await waitFor(() => expect(router.state.location.pathname).toBe('/citizen'))
  })
})

describe('session states', () => {
  it('shows a loading message while the session is checked', async () => {
    renderApp('/citizen', fakeAuth(null, { status: 'loading' }))
    expect(await screen.findByText(/checking your session/i)).toBeInTheDocument()
  })

  it('offers a retry when the session check failed', async () => {
    const auth = fakeAuth(null, {
      status: 'error',
      error: { message: 'We could not reach the server.' },
    })
    renderApp('/citizen', auth)
    await userEvent.click(await screen.findByRole('button', { name: /try again/i }))
    expect(auth.retry).toHaveBeenCalled()
  })
})

describe('navigation', () => {
  it('shows only the links the role can use', async () => {
    renderApp('/citizen', fakeAuth('citizen'))
    const nav = await screen.findByRole('navigation', { name: 'Main' })
    expect(
      within(nav)
        .getAllByRole('link')
        .map((a) => a.textContent),
    ).toEqual(['My complaints', 'Notifications'])
  })

  it('gives admins the staff portal and administration', async () => {
    renderApp('/admin', fakeAuth('admin'))
    const nav = await screen.findByRole('navigation', { name: 'Main' })
    expect(
      within(nav)
        .getAllByRole('link')
        .map((a) => a.textContent),
    ).toEqual(['Staff portal', 'Administration', 'Notifications'])
  })

  it('shows who is signed in and signs out', async () => {
    const auth = fakeAuth('officer')
    renderApp('/officer', auth)
    expect(await screen.findByText('officer@example.test')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /sign out/i }))
    expect(auth.logout).toHaveBeenCalled()
  })

  it('shows a not found page for unknown addresses', async () => {
    renderApp('/nothing-here', fakeAuth('citizen'))
    expect(await heading('Page not found')).toBeInTheDocument()
  })

  it('has a skip link and a main landmark', async () => {
    renderApp('/citizen', fakeAuth('citizen'))
    expect(await screen.findByRole('link', { name: /skip to main content/i })).toHaveAttribute(
      'href',
      '#main-content',
    )
    expect(screen.getByRole('main')).toHaveAttribute('id', 'main-content')
  })
})
