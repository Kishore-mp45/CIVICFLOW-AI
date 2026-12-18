import {
  BellIcon,
  LogOutIcon,
  MenuIcon,
  PanelLeftCloseIcon,
  PanelLeftOpenIcon,
  XIcon,
} from 'lucide-react'
import { useEffect, useLayoutEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'

import { getUnreadNotificationCount } from '@/api/analytics'
import { ROLE_LABELS, homePathFor, portalsFor } from '@/auth/roles'
import { useAuth } from '@/auth/useAuth'
import { Badge } from '@/components/ui/badge'
import { NotificationBell } from '@/components/notifications/NotificationBell'
import { cn } from '@/lib/utils'

import '@/styles/workspace.css'

import { Brand } from './Brand'
import { PORTAL_ICONS, SECTIONS } from './navigation'
import { SkipLink } from './SkipLink'

function navClass() {
  return 'ws-nav-link'
}

const SIDEBAR_KEY = 'civicflow.sidebar'

// Storage can be blocked by the browser; the sidebar then just starts open.
function readCollapsed() {
  try {
    return window.localStorage.getItem(SIDEBAR_KEY) === 'closed'
  } catch {
    return false
  }
}

/** Frame for every signed-in page: navigation for the user's role, notifications, sign out. */
export function PortalLayout() {
  const { user, logout } = useAuth()
  const portals = portalsFor(user.role)
  const [unreadCount, setUnreadCount] = useState(0)
  const [menuOpen, setMenuOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const { pathname } = useLocation()

  // The workspace theme (styles/workspace.css) applies only while this layout is on screen.
  useLayoutEffect(() => {
    document.documentElement.classList.add('cf-ws')
    return () => document.documentElement.classList.remove('cf-ws')
  }, [])

  const current =
    portals.find((portal) => pathname.startsWith(portal.path)) ??
    portals.find((portal) => portal.path === homePathFor(user.role))
  const sections = SECTIONS[current?.key] ?? []
  const currentSection = sections.find((item) => pathname.startsWith(item.to))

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

  function toggleSidebar() {
    setCollapsed(!collapsed)
    try {
      window.localStorage.setItem(SIDEBAR_KEY, collapsed ? 'open' : 'closed')
    } catch {
      // Not remembered; the toggle still works.
    }
  }

  // Closed, the sidebar is a rail of icons. The words stay for screen readers and as tooltips.
  const hidden = collapsed && 'lg:sr-only'
  const itemClass = (state) => cn(navClass(state), collapsed && 'lg:justify-center lg:px-0')
  const hint = (label) => (collapsed ? label : undefined)

  return (
    <div className="flex min-h-svh flex-col lg:flex-row">
      <SkipLink />
      <header
        className={cn(
          'border-b border-ink bg-ink text-ink-foreground lg:sticky lg:top-0 lg:flex lg:h-svh lg:shrink-0 lg:flex-col lg:overflow-x-hidden lg:overflow-y-auto lg:border-b-0',
          collapsed ? 'lg:w-20' : 'lg:w-60',
        )}
      >
        <button
          type="button"
          className={cn(
            'ws-side-button mt-3 flex size-10 shrink-0 items-center justify-center max-lg:hidden',
            collapsed ? 'self-center' : 'mr-3 self-end',
          )}
          aria-expanded={!collapsed}
          aria-controls="app-menu"
          aria-label={collapsed ? 'Open sidebar' : 'Close sidebar'}
          title={collapsed ? 'Open sidebar' : 'Close sidebar'}
          onClick={toggleSidebar}
        >
          {collapsed ? (
            <PanelLeftOpenIcon aria-hidden="true" />
          ) : (
            <PanelLeftCloseIcon aria-hidden="true" />
          )}
        </button>
        <div
          className={cn(
            'flex items-center justify-between gap-3 px-4 py-3 lg:px-5 lg:pt-1 lg:pb-5',
            collapsed && 'lg:flex-col lg:px-0',
          )}
        >
          <Brand
            to={homePathFor(user.role)}
            className={cn('text-ink-foreground', collapsed && 'lg:[&>span]:sr-only')}
          />
          <div className="flex items-center gap-1">
            <button
              type="button"
              className="ws-side-button flex size-11 items-center justify-center lg:hidden"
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
                    <NavLink
                      to={portal.path}
                      end
                      className={itemClass}
                      title={hint(portal.label)}
                      onClick={closeMenu}
                    >
                      <Icon aria-hidden="true" className="size-4.5 shrink-0" />
                      <span className={cn(hidden)}>{portal.label}</span>
                    </NavLink>
                  </li>
                )
              })}
              <li>
                <NavLink
                  to="/notifications"
                  className={itemClass}
                  title={hint('Notifications')}
                  onClick={closeMenu}
                >
                  <BellIcon aria-hidden="true" className="size-4.5 shrink-0" />
                  <span className={cn(hidden)}>Notifications</span>
                  {unreadCount > 0 ? (
                    <Badge
                      className={cn(
                        'ml-auto bg-signal text-signal-foreground tabular-nums',
                        hidden,
                      )}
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
              <p className={cn('px-3 pb-2 text-sm font-medium text-ink-muted', hidden)}>
                {current.key === 'citizen' ? 'Actions' : current.label}
              </p>
              <ul className="flex flex-col gap-1">
                {sections.map(({ to, label, icon: Icon }) => (
                  <li key={to}>
                    <NavLink to={to} className={itemClass} title={hint(label)} onClick={closeMenu}>
                      <Icon aria-hidden="true" className="size-4.5 shrink-0" />
                      <span className={cn(hidden)}>{label}</span>
                    </NavLink>
                  </li>
                ))}
              </ul>
            </nav>
          ) : null}

          <div className="mt-auto border-t border-ink-foreground/15 pt-3">
            <button
              type="button"
              className={cn(
                'ws-nav-link w-full cursor-pointer',
                collapsed && 'lg:justify-center lg:px-0',
              )}
              title={hint('Sign out')}
              onClick={logout}
            >
              <LogOutIcon aria-hidden="true" className="size-4.5 shrink-0" />
              <span className={cn(hidden)}>Sign out</span>
            </button>
          </div>
        </div>
      </header>
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="sticky top-0 z-20 flex min-h-14 items-center justify-between gap-4 border-b bg-background px-4 sm:px-6 lg:px-10">
          <p className="min-w-0 truncate text-sm text-muted-foreground" aria-label="Where you are">
            <span>{current?.label}</span>
            {currentSection ? (
              <>
                <span aria-hidden="true" className="px-2">
                  /
                </span>
                <span className="font-medium text-foreground">{currentSection.label}</span>
              </>
            ) : null}
          </p>
          <div className="flex shrink-0 items-center gap-3">
            <NotificationBell unreadCount={unreadCount} onChanged={announceChange} />
            <span aria-hidden="true" className="h-6 w-px bg-border" />
            <div className="flex items-center gap-3">
              <span
                aria-hidden="true"
                className="flex size-9 shrink-0 items-center justify-center rounded-sm bg-ink font-heading font-medium text-ink-foreground uppercase"
              >
                {user.email.slice(0, 1)}
              </span>
              <div className="min-w-0 text-sm leading-tight max-sm:hidden">
                <p className="max-w-52 truncate font-medium" title={user.email}>
                  {user.email}
                </p>
                <p className="text-muted-foreground">{ROLE_LABELS[user.role] ?? user.role}</p>
              </div>
            </div>
          </div>
        </div>
        <main
          id="main-content"
          tabIndex={-1}
          className="mx-auto w-full max-w-6xl min-w-0 flex-1 px-4 py-6 outline-none sm:px-6 sm:py-8 lg:px-10 lg:py-10"
        >
          <Outlet />
        </main>
      </div>
    </div>
  )
}
