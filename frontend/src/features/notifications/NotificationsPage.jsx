import {
  ArrowRightIcon,
  BellIcon,
  CheckCheckIcon,
  CircleAlertIcon,
  RefreshCwIcon,
} from 'lucide-react'
import { useContext, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import {
  getUnreadNotificationCount,
  listNotifications,
  markNotificationRead,
} from '@/api/analytics'
import { AuthContext } from '@/auth/auth-context'
import { ROLES, homePathFor } from '@/auth/roles'
import { PaginationBar } from '@/components/common/PaginationBar'
import { EmptyState, ErrorState, LoadingState } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Spinner } from '@/components/ui/spinner'
import { usePageTitle } from '@/hooks/usePageTitle'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'
import { describeStatus } from '@/utils/status'

const PAGE_SIZE = 20

function formatEventType(eventType) {
  if (!eventType) return 'Notification'
  // Status changes arrive as "complaint.<status>".
  if (eventType.startsWith('complaint.')) {
    return describeStatus(eventType.slice('complaint.'.length).toUpperCase()).label
  }
  if (eventType === 'duplicate_primary_closed') return 'Linked complaint needs review'
  return String(eventType)
    .replaceAll('_', ' ')
    .replace(/^\w/, (c) => c.toUpperCase())
}

function complaintLinkForRole(role, complaintId) {
  if (role === ROLES.OFFICER) {
    return { to: '/officer/work-orders', label: `Work orders (Complaint #${complaintId})` }
  }
  if (role === ROLES.STAFF || role === ROLES.ADMIN) {
    return { to: '/staff/reviews', label: `Review queue (Complaint #${complaintId})` }
  }
  return { to: `/citizen/complaints/${complaintId}`, label: 'View complaint' }
}

export default function NotificationsPage() {
  usePageTitle('Notifications')
  const auth = useContext(AuthContext)
  const role = auth?.user?.role
  const backPath = role ? homePathFor(role) : '/'

  const [params, setParams] = useSearchParams()
  const unreadOnly = params.get('unread') === 'true'
  const page = Math.max(1, Number(params.get('page')) || 1)
  const [refreshTick, setRefreshTick] = useState(0)

  const [result, setResult] = useState({ key: null, data: null, unreadCount: null, error: null })
  const [markingId, setMarkingId] = useState(null)
  const [actionError, setActionError] = useState(null)

  const requestKey = `${unreadOnly}:${page}:${refreshTick}`

  useEffect(() => {
    let active = true
    Promise.all([
      listNotifications({ unreadOnly, page, pageSize: PAGE_SIZE }),
      getUnreadNotificationCount().catch(() => null),
    ])
      .then(([data, countRes]) => {
        if (active) {
          setResult({
            key: requestKey,
            data,
            unreadCount: countRes?.unread_count ?? null,
            error: null,
          })
        }
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, unreadCount: null, error })
      })
    return () => {
      active = false
    }
  }, [unreadOnly, page, requestKey])

  const loading = result.key !== requestKey
  const data = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null
  const unreadCount = result.key === requestKey ? result.unreadCount : null
  const items = data?.items ?? []

  function updateFilter(nextUnreadOnly, nextPage = 1) {
    const next = { page: String(nextPage) }
    if (nextUnreadOnly) next.unread = 'true'
    setParams(next)
  }

  async function handleMarkRead(notificationId) {
    setMarkingId(notificationId)
    setActionError(null)
    try {
      await markNotificationRead(notificationId)
      window.dispatchEvent(new Event('notifications-changed'))
      setRefreshTick((tick) => tick + 1)
    } catch (err) {
      setActionError(err.message || 'Could not mark notification as read.')
    } finally {
      setMarkingId(null)
    }
  }

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          {role ? (
            <Link to={backPath} className="text-sm text-primary underline underline-offset-4">
              Back to home
            </Link>
          ) : null}
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <h1 className="text-2xl">Notifications</h1>
            {unreadCount !== null ? (
              <Badge variant={unreadCount > 0 ? 'default' : 'secondary'}>
                <BellIcon aria-hidden="true" data-icon="inline-start" />
                {unreadCount} unread
              </Badge>
            ) : null}
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Updates on complaint status changes, information requests, reviews, and work orders.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setRefreshTick((tick) => tick + 1)}
        >
          <RefreshCwIcon aria-hidden="true" data-icon="inline-start" />
          Refresh
        </Button>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="group" aria-label="Filter notifications" className="flex flex-wrap gap-2">
          <Button
            type="button"
            size="sm"
            variant={!unreadOnly ? 'default' : 'outline'}
            aria-pressed={!unreadOnly}
            onClick={() => updateFilter(false, 1)}
          >
            All
          </Button>
          <Button
            type="button"
            size="sm"
            variant={unreadOnly ? 'default' : 'outline'}
            aria-pressed={unreadOnly}
            onClick={() => updateFilter(true, 1)}
          >
            Unread only
          </Button>
        </div>
        {data ? (
          <p className="text-sm text-muted-foreground">
            {data.total} {data.total === 1 ? 'notification' : 'notifications'}
          </p>
        ) : null}
      </div>

      {actionError ? (
        <Alert variant="danger" role="alert">
          <CircleAlertIcon aria-hidden="true" />
          <AlertDescription>{actionError}</AlertDescription>
        </Alert>
      ) : null}

      {error ? (
        <ErrorState
          error={error}
          title="Notifications could not be loaded"
          onRetry={() => setRefreshTick((tick) => tick + 1)}
        />
      ) : loading && !data ? (
        <LoadingState label="Loading notifications" />
      ) : items.length === 0 ? (
        <EmptyState
          title={unreadOnly ? 'No unread notifications' : 'No notifications yet'}
          description={
            unreadOnly
              ? 'You have read all of your notifications. Switch to All to review earlier updates.'
              : 'When complaints or work orders you follow are updated, notifications will appear here.'
          }
          action={
            unreadOnly ? (
              <Button type="button" variant="outline" onClick={() => updateFilter(false, 1)}>
                Show all notifications
              </Button>
            ) : null
          }
        />
      ) : (
        <>
          <ul className="flex flex-col gap-3" aria-label="Notifications list">
            {items.map((item) => {
              const isUnread = !item.read_at
              const isBusy = markingId === item.id
              const linkTarget = item.complaint_id
                ? complaintLinkForRole(role, item.complaint_id)
                : null

              return (
                <li key={item.id}>
                  <Card className={cn(isUnread && 'border-primary/40 bg-secondary/20')}>
                    <CardContent className="flex flex-col gap-3 pt-5 sm:flex-row sm:items-start sm:justify-between">
                      <div className="flex min-w-0 flex-col gap-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant={isUnread ? 'default' : 'outline'}>
                            {formatEventType(item.event_type)}
                          </Badge>
                          {isUnread ? (
                            <Badge className="bg-tone-info text-tone-info-foreground">Unread</Badge>
                          ) : (
                            <span className="text-xs text-muted-foreground">
                              Read {formatDateTime(item.read_at)}
                            </span>
                          )}
                          <span className="text-xs text-muted-foreground">
                            {formatDateTime(item.created_at)}
                          </span>
                        </div>
                        <p className="text-sm">{item.message}</p>
                        {linkTarget ? (
                          <div>
                            <Link
                              to={linkTarget.to}
                              className="inline-flex items-center gap-1 text-sm font-medium text-primary underline underline-offset-4"
                            >
                              {linkTarget.label}
                              <ArrowRightIcon aria-hidden="true" className="size-3.5" />
                            </Link>
                          </div>
                        ) : null}
                      </div>

                      {isUnread ? (
                        <div className="shrink-0">
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            disabled={markingId !== null}
                            onClick={() => handleMarkRead(item.id)}
                          >
                            {isBusy ? (
                              <Spinner aria-hidden="true" role="presentation" />
                            ) : (
                              <CheckCheckIcon aria-hidden="true" data-icon="inline-start" />
                            )}
                            Mark as read
                          </Button>
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>
                </li>
              )
            })}
          </ul>

          {data ? (
            <PaginationBar
              page={page}
              pageCount={Math.max(1, Math.ceil(data.total / PAGE_SIZE))}
              onPageChange={(next) => updateFilter(unreadOnly, next)}
            />
          ) : null}
        </>
      )}
    </div>
  )
}
