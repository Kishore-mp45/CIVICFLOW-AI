import { BellIcon, LogOutIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'

import { getUnreadNotificationCount } from '@/api/analytics'
import { ROLE_LABELS, homePathFor, portalsFor } from '@/auth/roles'
import { useAuth } from '@/auth/useAuth'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { Brand } from './Brand'
import { SkipLink } from './SkipLink'

/** Frame for every signed-in page: navigation for the user's role, notifications, sign out. */
export function PortalLayout() {
  const { user, logout } = useAuth()
  const portals = portalsFor(user.role)
  const [unreadCount, setUnreadCount] = useState(0)

  useEffect(() => {
    let active = true
    async function loadUnread() {
      try {
        const data = await getUnreadNotificationCount()
        if (active && typeof data?.unread_count === 'number') {
          setUnreadCount(data.unread_count)
        }
      } catch {
        // Non-blocking: header remains usable if notifications endpoint is unavailable.
      }
    }
    loadUnread()
    const timer = setInterval(loadUnread, 30000)
    window.addEventListener('notifications-changed', loadUnread)
    return () => {
      active = false
      window.removeEventListener('notifications-changed', loadUnread)
      clearInterval(timer)
    }
  }, [user.id])

  return (
    <div className="flex min-h-svh flex-col">
      <SkipLink />
      <header className="border-b bg-card">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-1 px-4 py-2">
          <Brand to={homePathFor(user.role)} />
          <nav aria-label="Main" className="order-last w-full sm:order-none sm:w-auto sm:flex-1">
            <ul className="flex flex-wrap gap-1">
              {portals.map((portal) => (
                <li key={portal.key}>
                  <NavLink
                    to={portal.path}
                    className={({ isActive }) =>
                      cn(
                        'flex min-h-11 items-center rounded-md px-3 font-medium text-foreground hover:bg-muted',
                        isActive && 'bg-secondary text-secondary-foreground',
                      )
                    }
                  >
                    {portal.label}
                  </NavLink>
                </li>
              ))}
              <li>
                <NavLink
                  to="/notifications"
                  className={({ isActive }) =>
                    cn(
                      'flex min-h-11 items-center gap-2 rounded-md px-3 font-medium text-foreground hover:bg-muted',
                      isActive && 'bg-secondary text-secondary-foreground',
                    )
                  }
                >
                  <BellIcon aria-hidden="true" className="size-4" />
                  Notifications
                  {unreadCount > 0 ? (
                    <Badge variant="secondary" aria-label={`${unreadCount} unread notifications`}>
                      {unreadCount}
                    </Badge>
                  ) : null}
                </NavLink>
              </li>
            </ul>
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <div className="hidden text-right text-sm leading-tight sm:block">
              <p className="max-w-64 truncate font-medium" title={user.email}>
                {user.email}
              </p>
              <p className="text-muted-foreground">{ROLE_LABELS[user.role] ?? user.role}</p>
            </div>
            <Button variant="outline" onClick={logout}>
              <LogOutIcon aria-hidden="true" data-icon="inline-start" />
              Sign out
            </Button>
          </div>
        </div>
      </header>
      <main
        id="main-content"
        tabIndex={-1}
        className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 outline-none sm:py-8"
      >
        <Outlet />
      </main>
    </div>
  )
}
