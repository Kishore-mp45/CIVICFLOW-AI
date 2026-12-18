import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as api from '@/api/analytics'
import { AuthContext } from '@/auth/auth-context'
import { categoryOf, notificationTarget, timeAgo } from '@/utils/notifications'
import { fakeAuth } from '@/test/utils'

import { NotificationBell } from './NotificationBell'

vi.mock('@/api/analytics', () => ({
  listNotifications: vi.fn(),
  markNotificationRead: vi.fn(),
  markAllNotificationsRead: vi.fn(),
  getUnreadNotificationCount: vi.fn(),
}))

const ITEMS = [
  {
    id: 1,
    complaint_id: 42,
    event_type: 'complaint.assigned',
    message: 'CF-42: Your complaint was assigned to a department.',
    read_at: null,
    created_at: new Date(Date.now() - 5 * 60000).toISOString(),
  },
  {
    id: 2,
    complaint_id: 42,
    event_type: 'complaint.needs_info',
    message: 'CF-42: More information is needed from you.',
    read_at: '2026-12-01T10:00:00Z',
    created_at: '2026-12-01T09:00:00Z',
  },
]

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>
}

function renderBell(role, { unreadCount = 1, onChanged = vi.fn() } = {}) {
  render(
    <AuthContext.Provider value={fakeAuth(role)}>
      <MemoryRouter initialEntries={['/start']}>
        <NotificationBell unreadCount={unreadCount} onChanged={onChanged} />
        <Routes>
          <Route path="*" element={<Where />} />
        </Routes>
      </MemoryRouter>
    </AuthContext.Provider>,
  )
  return onChanged
}

describe('notification helpers', () => {
  it('sorts event types into the categories', () => {
    expect(categoryOf('complaint.needs_info')).toBe('verification')
    expect(categoryOf('complaint.under_review')).toBe('updates')
    expect(categoryOf('duplicate_primary_closed')).toBe('approvals')
    expect(categoryOf('complaint.assigned')).toBe('assignments')
    expect(categoryOf('work_order_assigned')).toBe('assignments')
    expect(categoryOf('complaint.resolved')).toBe('resolutions')
    expect(categoryOf('complaint.processing')).toBe('updates')
    expect(categoryOf('sla.breach_warning')).toBe('sla')
    expect(categoryOf('brand_new_event')).toBe('updates')
  })

  it('points each role at a page it may open', () => {
    expect(notificationTarget('citizen', 42).to).toBe('/citizen/complaints/42')
    expect(notificationTarget('staff', 42).to).toBe('/staff/reviews')
    expect(notificationTarget('admin', 42).to).toBe('/staff/reviews')
    expect(notificationTarget('officer', 42).to).toBe('/officer/work-orders')
    expect(notificationTarget('citizen', null)).toBeNull()
  })

  it('writes recent times as relative and leaves old ones to the full date', () => {
    const now = Date.parse('2026-12-10T12:00:00Z')
    expect(timeAgo('2026-12-10T11:55:00Z', now)).toMatch(/5 minutes ago/)
    expect(timeAgo('2026-11-01T11:55:00Z', now)).toBeNull()
  })
})

describe.each(['citizen', 'staff', 'admin'])('NotificationBell as %s', (role) => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.listNotifications.mockResolvedValue({ items: ITEMS, total: 2, page: 1, page_size: 8 })
    api.markNotificationRead.mockResolvedValue({})
    api.markAllNotificationsRead.mockResolvedValue({ updated: 1 })
  })

  it('shows the unread count on the bell', () => {
    renderBell(role, { unreadCount: 3 })
    const bell = screen.getByRole('button', { name: 'Notifications, 3 unread' })
    expect(bell).toHaveTextContent('3')
  })

  it('has no count when everything is read', () => {
    renderBell(role, { unreadCount: 0 })
    expect(
      screen.getByRole('button', { name: 'Notifications, none unread' }),
    ).not.toHaveTextContent(/\d/)
  })

  it('opens a panel with categorised notifications', async () => {
    renderBell(role)
    await userEvent.click(screen.getByRole('button', { name: /Notifications, 1 unread/ }))
    expect(
      await screen.findByText('CF-42: Your complaint was assigned to a department.'),
    ).toBeVisible()
    expect(screen.getByText('New')).toBeVisible()
    expect(screen.getByRole('link', { name: 'View all notifications' })).toHaveAttribute(
      'href',
      '/notifications',
    )
  })

  it('marks one as read and goes to where the role should look', async () => {
    const onChanged = renderBell(role)
    await userEvent.click(screen.getByRole('button', { name: /Notifications, 1 unread/ }))
    await userEvent.click(
      await screen.findByText('CF-42: Your complaint was assigned to a department.'),
    )
    expect(api.markNotificationRead).toHaveBeenCalledWith(1)
    expect(onChanged).toHaveBeenCalled()
    const expected = notificationTarget(role, 42).to
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent(expected))
  })

  it('marks everything as read', async () => {
    const onChanged = renderBell(role)
    await userEvent.click(screen.getByRole('button', { name: /Notifications, 1 unread/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'Mark all as read' }))
    expect(api.markAllNotificationsRead).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(onChanged).toHaveBeenCalled())
  })

  it('disables mark all when nothing is unread', async () => {
    renderBell(role, { unreadCount: 0 })
    await userEvent.click(screen.getByRole('button', { name: /none unread/ }))
    expect(await screen.findByRole('button', { name: 'Mark all as read' })).toBeDisabled()
  })

  it('says so when the list cannot be loaded', async () => {
    api.listNotifications.mockRejectedValue(new Error('down'))
    renderBell(role)
    await userEvent.click(screen.getByRole('button', { name: /Notifications, 1 unread/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Notifications could not be loaded.')
  })
})
