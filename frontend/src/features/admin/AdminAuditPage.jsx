import { ChevronDownIcon, ChevronRightIcon, CircleAlertIcon, RefreshCwIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { listAuditLogs } from '@/api/analytics'
import { PaginationBar } from '@/components/common/PaginationBar'
import { TextField } from '@/components/common/TextField'
import { EmptyState, ErrorState, LoadingState } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCaption,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { usePageTitle } from '@/hooks/usePageTitle'
import { formatDateTime } from '@/utils/format'

const PAGE_SIZE = 25

const isId = (value) => /^\d+$/.test(value)

function formatActor(entry) {
  if (entry.actor_email) {
    return entry.actor_role ? `${entry.actor_email} (${entry.actor_role})` : entry.actor_email
  }
  if (entry.actor_id != null) {
    return entry.actor_role
      ? `User #${entry.actor_id} (${entry.actor_role})`
      : `User #${entry.actor_id}`
  }
  return 'System'
}

export default function AdminAuditPage() {
  usePageTitle('Audit trail')
  const [params, setParams] = useSearchParams()

  const complaintIdParam = params.get('complaint_id') || ''
  const actorIdParam = params.get('actor_id') || ''
  const actionParam = params.get('action') || ''
  const dateFromParam = params.get('date_from') || ''
  const dateToParam = params.get('date_to') || ''
  const page = Math.max(1, Number(params.get('page')) || 1)

  const [draftComplaintId, setDraftComplaintId] = useState(complaintIdParam)
  const [draftActorId, setDraftActorId] = useState(actorIdParam)
  const [draftAction, setDraftAction] = useState(actionParam)
  const [draftDateFrom, setDraftDateFrom] = useState(dateFromParam)
  const [draftDateTo, setDraftDateTo] = useState(dateToParam)
  const [filterError, setFilterError] = useState(null)

  const [refreshTick, setRefreshTick] = useState(0)
  const [expandedIds, setExpandedIds] = useState(() => new Set())
  const [result, setResult] = useState({ key: null, data: null, error: null })

  const requestKey = `${complaintIdParam}:${actorIdParam}:${actionParam}:${dateFromParam}:${dateToParam}:${page}:${refreshTick}`

  useEffect(() => {
    let active = true
    listAuditLogs({
      // Digits are an ID; anything else is a reference or an email address.
      complaintId: isId(complaintIdParam) ? Number(complaintIdParam) : undefined,
      complaintReference: isId(complaintIdParam) ? undefined : complaintIdParam,
      actorId: isId(actorIdParam) ? Number(actorIdParam) : undefined,
      actorEmail: isId(actorIdParam) ? undefined : actorIdParam,
      action: actionParam || undefined,
      dateFrom: dateFromParam || undefined,
      dateTo: dateToParam || undefined,
      page,
      pageSize: PAGE_SIZE,
    })
      .then((data) => {
        if (active) setResult({ key: requestKey, data, error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [complaintIdParam, actorIdParam, actionParam, dateFromParam, dateToParam, page, requestKey])

  const loading = result.key !== requestKey
  const data = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null
  const items = data?.items ?? []

  function toggleExpanded(id) {
    setExpandedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) {
        next.delete(id)
      } else {
        next.add(id)
      }
      return next
    })
  }

  function handleApply(event) {
    event.preventDefault()
    if (draftDateFrom && draftDateTo && draftDateFrom > draftDateTo) {
      setFilterError('From date must be on or before To date.')
      return
    }
    setFilterError(null)
    const next = { page: '1' }
    if (draftComplaintId.trim()) next.complaint_id = draftComplaintId.trim()
    if (draftActorId.trim()) next.actor_id = draftActorId.trim()
    if (draftAction.trim()) next.action = draftAction.trim()
    if (draftDateFrom) next.date_from = draftDateFrom
    if (draftDateTo) next.date_to = draftDateTo
    setParams(next)
  }

  function handleClear() {
    setDraftComplaintId('')
    setDraftActorId('')
    setDraftAction('')
    setDraftDateFrom('')
    setDraftDateTo('')
    setFilterError(null)
    setParams({})
  }

  function goToPage(nextPage) {
    const next = new URLSearchParams(params)
    next.set('page', String(nextPage))
    setParams(next)
  }

  const hasActiveFilters = Boolean(
    complaintIdParam || actorIdParam || actionParam || dateFromParam || dateToParam,
  )

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to="/admin" className="text-sm text-primary underline underline-offset-4">
            Back to administration
          </Link>
          <h1 className="mt-2 text-2xl">Audit trail</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Inspect append-only records of administrative changes, review decisions, work orders,
            and authentication actions.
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

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Search audit events</CardTitle>
          <CardDescription>Filter by complaint, user, action name, or date range.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleApply} noValidate className="flex flex-col gap-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <TextField
                label="Complaint reference or ID"
                name="complaint_id"
                value={draftComplaintId}
                onChange={(event) => {
                  setDraftComplaintId(event.target.value)
                  setFilterError(null)
                }}
                placeholder="e.g. 42"
              />
              <TextField
                label="User email or ID"
                name="actor_id"
                value={draftActorId}
                onChange={(event) => {
                  setDraftActorId(event.target.value)
                  setFilterError(null)
                }}
                placeholder="e.g. name@example.org"
              />
              <TextField
                label="Action"
                name="action"
                value={draftAction}
                onChange={(event) => {
                  setDraftAction(event.target.value)
                  setFilterError(null)
                }}
                placeholder="e.g. review.approve"
              />
              <TextField
                label="From date"
                name="date_from"
                type="date"
                value={draftDateFrom}
                onChange={(event) => {
                  setDraftDateFrom(event.target.value)
                  setFilterError(null)
                }}
              />
              <TextField
                label="To date"
                name="date_to"
                type="date"
                value={draftDateTo}
                onChange={(event) => {
                  setDraftDateTo(event.target.value)
                  setFilterError(null)
                }}
              />
            </div>

            {filterError ? (
              <Alert variant="danger" role="alert">
                <CircleAlertIcon aria-hidden="true" />
                <AlertDescription>{filterError}</AlertDescription>
              </Alert>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex gap-2">
                <Button type="submit">Apply filters</Button>
                {hasActiveFilters ||
                draftComplaintId ||
                draftActorId ||
                draftAction ||
                draftDateFrom ||
                draftDateTo ? (
                  <Button type="button" variant="outline" onClick={handleClear}>
                    Clear
                  </Button>
                ) : null}
              </div>
              {data ? (
                <p className="text-sm text-muted-foreground">
                  {data.total} {data.total === 1 ? 'entry' : 'entries'}
                </p>
              ) : null}
            </div>
          </form>
        </CardContent>
      </Card>

      {error ? (
        <ErrorState
          error={error}
          title="Audit logs could not be loaded"
          onRetry={() => setRefreshTick((tick) => tick + 1)}
        />
      ) : loading && !data ? (
        <LoadingState label="Loading audit log entries" />
      ) : items.length === 0 ? (
        <EmptyState
          title="No audit entries found"
          description={
            hasActiveFilters
              ? 'No audit events match your current filters.'
              : 'Audit records will appear here as actions occur across the platform.'
          }
          action={
            hasActiveFilters ? (
              <Button type="button" variant="outline" onClick={handleClear}>
                Clear filters
              </Button>
            ) : null
          }
        />
      ) : (
        <>
          <div className="rounded-lg border bg-card">
            <Table>
              <TableCaption className="sr-only">Audit log entries</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">Timestamp</TableHead>
                  <TableHead scope="col">Action</TableHead>
                  <TableHead scope="col">Entity</TableHead>
                  <TableHead scope="col">Actor</TableHead>
                  <TableHead scope="col">Reason</TableHead>
                  <TableHead scope="col" className="text-right">
                    Details
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {items.map((entry) => {
                  const hasDiff = entry.before !== null || entry.after !== null
                  const isExpanded = expandedIds.has(entry.id)
                  const diffRows = []

                  diffRows.push(
                    <TableRow key={`row-${entry.id}`}>
                      <TableCell className="text-sm whitespace-nowrap">
                        {formatDateTime(entry.created_at)}
                      </TableCell>
                      <TableCell>
                        <Badge variant="outline" className="font-mono text-xs">
                          {entry.action}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-sm whitespace-nowrap">
                        {entry.entity_type}
                        {entry.entity_id ? ` #${entry.entity_id}` : ''}
                      </TableCell>
                      <TableCell className="text-sm">{formatActor(entry)}</TableCell>
                      <TableCell className="max-w-xs text-sm text-muted-foreground">
                        {entry.reason || '—'}
                      </TableCell>
                      <TableCell className="text-right">
                        {hasDiff || entry.request_id ? (
                          <Button
                            type="button"
                            variant="ghost"
                            size="sm"
                            aria-expanded={isExpanded}
                            onClick={() => toggleExpanded(entry.id)}
                          >
                            {isExpanded ? (
                              <ChevronDownIcon aria-hidden="true" data-icon="inline-start" />
                            ) : (
                              <ChevronRightIcon aria-hidden="true" data-icon="inline-start" />
                            )}
                            {isExpanded ? 'Hide JSON' : 'View JSON'}
                          </Button>
                        ) : (
                          <span className="text-xs text-muted-foreground">None</span>
                        )}
                      </TableCell>
                    </TableRow>,
                  )

                  if (isExpanded) {
                    diffRows.push(
                      <TableRow key={`diff-${entry.id}`} className="bg-muted/20 hover:bg-muted/20">
                        <TableCell colSpan={6} className="p-4">
                          <div className="flex flex-col gap-3">
                            {entry.request_id ? (
                              <p className="text-xs text-muted-foreground">
                                Request ID:{' '}
                                <code className="font-mono text-foreground">
                                  {entry.request_id}
                                </code>
                              </p>
                            ) : null}
                            <div className="grid gap-4 md:grid-cols-2">
                              <div>
                                <p className="mb-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">
                                  Before
                                </p>
                                <pre className="max-h-64 overflow-auto rounded-md border bg-card p-3 font-mono text-xs">
                                  {entry.before !== null
                                    ? JSON.stringify(entry.before, null, 2)
                                    : 'null'}
                                </pre>
                              </div>
                              <div>
                                <p className="mb-1 text-xs font-medium tracking-wide text-muted-foreground uppercase">
                                  After
                                </p>
                                <pre className="max-h-64 overflow-auto rounded-md border bg-card p-3 font-mono text-xs">
                                  {entry.after !== null
                                    ? JSON.stringify(entry.after, null, 2)
                                    : 'null'}
                                </pre>
                              </div>
                            </div>
                          </div>
                        </TableCell>
                      </TableRow>,
                    )
                  }

                  return diffRows
                })}
              </TableBody>
            </Table>
          </div>

          {data ? (
            <PaginationBar
              page={page}
              pageCount={Math.max(1, Math.ceil(data.total / PAGE_SIZE))}
              onPageChange={goToPage}
            />
          ) : null}
        </>
      )}
    </div>
  )
}
