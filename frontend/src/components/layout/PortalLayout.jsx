import { BellIcon, LogOutIcon, MenuIcon, XIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'

import { getUnreadNotificationCount } from '@/api/analytics'
import { ROLE_LABELS, homePathFor, portalsFor } from '@/auth/roles'
import { useAuth } from '@/auth/useAuth'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { NotificationBell } from '@/components/notifications/NotificationBell'
import { cn } from '@/lib/utils'

import { Brand } from './Brand'
import { PORTAL_ICONS, SECTIONS } from './navigation'
import { SkipLink } from './SkipLink'

function navClass({ isActive }) {
  return cn(
    'flex min-h-11 items-center gap-3 rounded-lg px-3 text-[0.95rem] font-medium text-ink-muted transition-colors hover:bg-white/10 hover:text-ink-foreground',
    isActive &&
      'bg-background text-foreground shadow-[inset_3px_0_0_var(--primary)] hover:bg-background hover:text-foreground',
  )
}

/** Frame for every signed-in page: navigation for the user's role, notifications, sign out. */
export function PortalLayout() {
  const { user, logout } = useAuth()
  const portals = portalsFor(user.role)
  const [unreadCount, setUnreadCount] = useState(0)
  const [menuOpen, setMenuOpen] = useState(false)
  const { pathname } = useLocation()
  const current =
    portals.find((portal) => pathname.startsWith(portal.path)) ??
    portals.find((portal) => portal.path === homePathFor(user.role))
  const sections = SECTIONS[current?.key] ?? []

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

  const announceChange = () => window.dispatchEvent(new Event('notifications-changed'))

  const closeMenu = () => setMenuOpen(false)

  return (
    <div className="flex min-h-svh flex-col lg:flex-row">
      <SkipLink />
      <header className="border-foreground/20 bg-ink text-ink-foreground max-lg:border-b lg:border-r lg:sticky lg:top-0 lg:flex lg:h-svh lg:w-64 lg:shrink-0 lg:flex-col lg:overflow-y-auto">
        <div className="flex items-center justify-between gap-3 px-4 py-3 lg:px-5 lg:py-5">
          <Brand to={homePathFor(user.role)} tone="dark" />
          <div className="flex items-center gap-1">
            <NotificationBell unreadCount={unreadCount} onChanged={announceChange} />
            <button
              type="button"
              className="flex size-11 items-center justify-center rounded-sm hover:bg-white/10 lg:hidden"
              aria-expanded={menuOpen}
              aria-controls="app-menu"
              aria-label={menuOpen ? 'Close menu' : 'Open menu'}
              onClick={() => setMenuOpen((open) => !open)}
            >
              {menuOpen ? <XIcon aria-hidden="true" /> : <MenuIcon aria-hidden="true" />}
            </button>
          </div>
        </div>

        <div
          id="app-menu"
          className={cn('flex flex-1 flex-col gap-6 px-3 pb-4', !menuOpen && 'max-lg:hidden')}
        >
          <nav aria-label="Main">
            <ul className="flex flex-col gap-1">
              {portals.map((portal) => {
                const Icon = PORTAL_ICONS[portal.key]
                return (
                  <li key={portal.key}>
                    <NavLink to={portal.path} end className={navClass} onClick={closeMenu}>
                      <Icon aria-hidden="true" className="size-4.5" />
                      {portal.label}
                    </NavLink>
                  </li>
                )
              })}
              <li>
                <NavLink to="/notifications" className={navClass} onClick={closeMenu}>
                  <BellIcon aria-hidden="true" className="size-4.5" />
                  Notifications
                  {unreadCount > 0 ? (
                    <Badge
                      className="ml-auto bg-primary text-primary-foreground"
                      aria-label={`${unreadCount} unread notifications`}
                    >
                      {unreadCount}
                    </Badge>
                  ) : null}
                </NavLink>
              </li>
            </ul>
          </nav>

          {sections.length > 0 ? (
            <nav aria-label="Sections">
              <p className="px-3 pb-2 text-xs font-semibold tracking-widest text-ink-muted uppercase">
                {current.key === 'citizen' ? 'Actions' : current.label}
              </p>
              <ul className="flex flex-col gap-1">
                {sections.map(({ to, label, icon: Icon }) => (
                  <li key={to}>
                    <NavLink to={to} className={navClass} onClick={closeMenu}>
                      <Icon aria-hidden="true" className="size-4.5" />
                      {label}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </nav>
          ) : null}

          <div className="mt-auto flex flex-col gap-3 border-t border-ink-foreground/20 pt-4">
            <div className="flex items-center gap-3 px-2">
              <span
                aria-hidden="true"
                className="flex size-9 shrink-0 items-center justify-center rounded-sm bg-background font-heading font-medium text-foreground uppercase"
              >
                {user.email.slice(0, 1)}
              </span>
              <div className="min-w-0 text-sm leading-tight">
                <p className="truncate font-medium" title={user.email}>
                  {user.email}
                </p>
                <p className="text-ink-muted">{ROLE_LABELS[user.role] ?? user.role}</p>
              </div>
            </div>
            <Button
              variant="ghost"
              className="justify-start text-ink-muted hover:bg-white/10 hover:text-ink-foreground"
              onClick={logout}
            >
              <LogOutIcon aria-hidden="true" data-icon="inline-start" />
              Sign out
            </Button>
          </div>
        </div>
      </header>
      <main
        id="main-content"
        tabIndex={-1}
        className={cn(
          'w-full min-w-0 flex-1 outline-none',
          // The city view is a full-bleed stage; every other page keeps the reading width.
          /\/city\/?$/.test(pathname)
            ? 'relative'
            : 'mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8 lg:px-10 lg:py-10',
        )}
      >
        <Outlet />
      </main>
    </div>
  )
}
