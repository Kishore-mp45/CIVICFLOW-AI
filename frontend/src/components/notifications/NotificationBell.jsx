import { BellIcon, CheckCheckIcon } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import { listNotifications, markAllNotificationsRead, markNotificationRead } from '@/api/analytics'
import { useAuth } from '@/auth/useAuth'
import { Button } from '@/components/ui/button'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { Spinner } from '@/components/ui/spinner'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'
import { describeNotification, notificationTarget, timeAgo } from '@/utils/notifications'

import { NotificationIcon } from './NotificationIcon'

const PANEL_SIZE = 8

/**
 * Bell with the unread count in the header, and a panel with the latest notifications.
 * The count comes from the layout, which already refreshes it every 30 seconds.
 */
export function NotificationBell({ unreadCount, onChanged }) {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(async () => {
    try {
      const data = await listNotifications({ page: 1, pageSize: PANEL_SIZE })
      setItems(data.items)
      setError(null)
    } catch {
      setError('Notifications could not be loaded.')
    }
  }, [])

  useEffect(() => {
    // The panel shows fresh data every time it opens.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (open) load()
  }, [open, load, unreadCount])

  async function openItem(item) {
    setOpen(false)
    if (!item.read_at) {
      try {
        await markNotificationRead(item.id)
        onChanged()
      } catch {
        // Opening the complaint matters more than the read mark; the count refreshes later.
      }
    }
    const target = notificationTarget(user.role, item.complaint_id)
    if (target) navigate(target.to)
  }

  async function markAll() {
    setBusy(true)
    try {
      await markAllNotificationsRead()
      onChanged()
      await load()
    } catch {
      setError('Could not mark notifications as read.')
    } finally {
      setBusy(false)
    }
  }

  const label =
    unreadCount > 0 ? `Notifications, ${unreadCount} unread` : 'Notifications, none unread'

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={label}
          className="relative flex size-11 items-center justify-center rounded-sm hover:bg-white/10 focus-visible:ring-[3px] focus-visible:ring-ring focus-visible:outline-hidden"
        >
          <BellIcon aria-hidden="true" />
          {unreadCount > 0 ? (
            <span
              aria-hidden="true"
              className="absolute top-1 right-0.5 flex min-w-5 items-center justify-center rounded-full bg-primary px-1 text-xs leading-5 font-semibold text-primary-foreground"
            >
              {unreadCount > 99 ? '99+' : unreadCount}
            </span>
          ) : null}
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" aria-label="Notifications">
        <div className="flex items-center justify-between gap-2 border-b px-4 py-3">
          <h2 className="text-base">Notifications</h2>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={busy || unreadCount === 0}
            onClick={markAll}
          >
            {busy ? (
              <Spinner aria-hidden="true" role="presentation" />
            ) : (
              <CheckCheckIcon aria-hidden="true" data-icon="inline-start" />
            )}
            Mark all as read
          </Button>
        </div>

        <div className="max-h-96 overflow-y-auto" aria-live="polite">
          {error ? (
            <p role="alert" className="px-4 py-6 text-sm text-destructive">
              {error}
            </p>
          ) : items === null ? (
            <p className="px-4 py-6 text-sm text-muted-foreground">Loading…</p>
          ) : items.length === 0 ? (
            <p className="px-4 py-6 text-sm text-muted-foreground">No notifications yet.</p>
          ) : (
            <ul>
              {items.map((item) => {
                const { title } = describeNotification(item)
                const unread = !item.read_at
                return (
                  <li key={item.id} className="border-b last:border-b-0">
                    <button
                      type="button"
                      onClick={() => openItem(item)}
                      className={cn(
                        'flex min-h-11 w-full items-start gap-3 px-4 py-3 text-left hover:bg-muted focus-visible:bg-muted focus-visible:outline-hidden',
                        unread && 'bg-secondary/30',
                      )}
                    >
                      <NotificationIcon eventType={item.event_type} />
                      <span className="flex min-w-0 flex-1 flex-col gap-0.5">
                        <span className="flex items-center gap-2 text-sm font-medium">
                          {title}
                          {unread ? (
                            <span className="rounded-full bg-primary px-1.5 text-xs text-primary-foreground">
                              New
                            </span>
                          ) : null}
                        </span>
                        <span className="text-sm break-words">{item.message}</span>
                        <time
                          dateTime={item.created_at}
                          title={formatDateTime(item.created_at)}
                          className="text-xs text-muted-foreground"
                        >
                          {timeAgo(item.created_at) ?? formatDateTime(item.created_at)}
                        </time>
                      </span>
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </div>

        <div className="border-t px-4 py-3">
          <Link
            to="/notifications"
            onClick={() => setOpen(false)}
            className="text-sm font-medium text-primary underline underline-offset-4"
          >
            View all notifications
          </Link>
        </div>
      </PopoverContent>
    </Popover>
  )
}
