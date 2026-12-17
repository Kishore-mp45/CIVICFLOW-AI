import { priorityLabel } from '@/utils/priority'
import { AlertTriangleIcon, ArrowRightIcon, RefreshCwIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import { listReviews } from '@/api/reviews'
import { DataTable } from '@/components/common/DataTable'
import { PaginationBar } from '@/components/common/PaginationBar'
import { StatusBadge } from '@/components/common/StatusBadge'
import { ErrorState } from '@/components/common/states'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/usePageTitle'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'

const PAGE_SIZE = 20

const STATUS_FILTERS = [
  { value: 'open', label: 'Open' },
  { value: 'decided', label: 'Decided' },
  { value: 'all', label: 'All' },
]

const ALLOWED_STATUSES = new Set(STATUS_FILTERS.map((item) => item.value))

const TONE_CLASSES = {
  neutral: 'bg-tone-neutral text-tone-neutral-foreground',
  info: 'bg-tone-info text-tone-info-foreground',
  progress: 'bg-tone-progress text-tone-progress-foreground',
  warning: 'bg-tone-warning text-tone-warning-foreground',
  success: 'bg-tone-success text-tone-success-foreground',
  danger: 'bg-tone-danger text-tone-danger-foreground',
}

const REASON_LABELS = {
  urgent_hazard: 'Urgent: danger to life',
  possible_hazard: 'Possible hazard',
  low_confidence: 'Low AI confidence',
  poor_evidence: 'Evidence is unclear',
  other_or_multiple_issues: 'Other or multiple issues',
  contradiction: 'Contradiction in report',
  location_problem: 'Check the location',
  missing_factor: 'Priority information missing',
  no_or_multiple_departments: 'Confirm department',
  missing_details: 'Details missing',
  possible_duplicate: 'Possible duplicate',
  details_still_missing: 'Details still missing',
  out_of_jurisdiction: 'Outside jurisdiction',
  unclear_jurisdiction: 'Unclear jurisdiction',
  missing_department: 'No matching department',
  no_department_match: 'No matching department',
  pilot_approval: 'Pilot approval',
  agent_failure: 'AI processing failure',
  work_order_returned: 'Returned work order',
  primary_complaint_closed: 'Linked primary complaint closed',
  reopen_requested: 'Reopen requested',
  multiple_issues: 'Multiple issues',
}

const DECISION_LABELS = {
  approve: 'Approved',
  edit: 'Edited & continued',
  reject: 'Rejected',
  confirm_duplicate: 'Confirmed duplicate',
  request_information: 'Requested info',
  assign_manually: 'Assigned manually',
  decline_reopen: 'Declined reopen',
}

const PRIORITY_TONES = {
  low: 'neutral',
  medium: 'info',
  high: 'warning',
  critical: 'danger',
}

function formatCode(code) {
  if (!code) return ''
  return String(code)
    .replaceAll('_', ' ')
    .replace(/^\w/, (c) => c.toUpperCase())
}

function isHazardTask(task) {
  return Boolean(task?.is_hazard) || (task?.reasons ?? []).includes('possible_hazard')
}

function ReasonBadges({ task }) {
  const reasons = task?.reasons ?? []
  const hazard = isHazardTask(task)

  if (reasons.length === 0 && !hazard) {
    return (
      <span className="text-sm text-muted-foreground">{formatCode(task?.step) || 'Review'}</span>
    )
  }

  return (
    <div className="flex flex-wrap gap-1.5">
      {hazard && !reasons.includes('possible_hazard') ? (
        <Badge className={cn(TONE_CLASSES.danger, 'font-semibold')}>
          <AlertTriangleIcon aria-hidden="true" data-icon="inline-start" />
          Possible hazard
        </Badge>
      ) : null}
      {reasons.map((reason) => {
        const isHazardReason = reason.endsWith('_hazard')
        return (
          <Badge
            key={reason}
            className={cn(
              isHazardReason ? TONE_CLASSES.danger : TONE_CLASSES.warning,
              isHazardReason && 'font-semibold',
            )}
          >
            {isHazardReason ? (
              <AlertTriangleIcon aria-hidden="true" data-icon="inline-start" />
            ) : null}
            {REASON_LABELS[reason] ?? formatCode(reason)}
          </Badge>
        )
      })}
    </div>
  )
}

function TaskStatusBadge({ task }) {
  if (task.status === 'open') {
    return <Badge className={TONE_CLASSES.warning}>Open</Badge>
  }
  if (task.status === 'decided') {
    const label = DECISION_LABELS[task.decision] ?? formatCode(task.decision) ?? 'Decided'
    return <Badge className={TONE_CLASSES.success}>{label}</Badge>
  }
  return <Badge className={TONE_CLASSES.neutral}>{formatCode(task.status)}</Badge>
}

export default function ReviewQueuePage() {
  usePageTitle('Review queue')
  const [params, setParams] = useSearchParams()
  const rawStatus = params.get('status') || 'open'
  const status = ALLOWED_STATUSES.has(rawStatus) ? rawStatus : 'open'
  const page = Math.max(1, Number(params.get('page')) || 1)
  const [refreshTick, setRefreshTick] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: null })

  const requestKey = `${status}:${page}:${refreshTick}`

  useEffect(() => {
    let active = true
    listReviews({ status, page, pageSize: PAGE_SIZE })
      .then((data) => {
        if (active) setResult({ key: requestKey, data, error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [status, page, requestKey])

  const loading = result.key !== requestKey
  const data = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null
  const rows = data?.items ?? []
  const hazardCount = rows.filter((task) => task.status === 'open' && isHazardTask(task)).length

  function updateFilter(nextStatus, nextPage = 1) {
    setParams({ status: nextStatus, page: String(nextPage) })
  }

  const columns = [
    {
      key: 'complaint',
      header: 'Complaint',
      cell: (task) => {
        const hazard = isHazardTask(task)
        return (
          <div className="flex min-w-56 flex-col gap-1">
            <div className="flex flex-wrap items-center gap-2">
              <Link
                className="font-medium text-primary underline underline-offset-4"
                to={`/staff/reviews/${task.id}`}
              >
                {task.complaint_reference || `Complaint #${task.complaint_id}`}
              </Link>
              {hazard ? (
                <Badge className={cn(TONE_CLASSES.danger, 'font-semibold')}>
                  <AlertTriangleIcon aria-hidden="true" data-icon="inline-start" />
                  Hazard
                </Badge>
              ) : null}
              {task.priority_level ? (
                <Badge className={TONE_CLASSES[PRIORITY_TONES[task.priority_level] ?? 'neutral']}>
                  {priorityLabel(task.priority_level)}
                </Badge>
              ) : null}
            </div>
            {task.category?.name ? (
              <span className="text-xs font-medium text-muted-foreground">
                {task.category.name}
              </span>
            ) : null}
            <p className="line-clamp-2 max-w-md text-sm text-muted-foreground">
              {task.complaint_description || 'Submitted with files only.'}
            </p>
          </div>
        )
      },
    },
    {
      key: 'reasons',
      header: 'Review triggers',
      cell: (task) => (
        <div className="flex max-w-xs flex-col gap-1">
          <ReasonBadges task={task} />
          {task.detail ? (
            <p className="line-clamp-2 text-xs text-muted-foreground">{task.detail}</p>
          ) : null}
        </div>
      ),
    },
    {
      key: 'complaint_status',
      header: 'Complaint status',
      cell: (task) => <StatusBadge status={task.complaint_status} />,
    },
    {
      key: 'task_status',
      header: 'Review',
      cell: (task) => <TaskStatusBadge task={task} />,
    },
    {
      key: 'created_at',
      header: 'Queued',
      cell: (task) => (
        <div className="flex flex-col gap-0.5 text-sm whitespace-nowrap">
          <span>{formatDateTime(task.created_at)}</span>
          {task.decided_at ? (
            <span className="text-xs text-muted-foreground">
              Decided {formatDateTime(task.decided_at)}
            </span>
          ) : null}
        </div>
      ),
    },
    {
      key: 'action',
      header: 'Action',
      className: 'text-right',
      cell: (task) => (
        <Button asChild size="sm" variant={task.status === 'open' ? 'default' : 'outline'}>
          <Link to={`/staff/reviews/${task.id}`}>
            {task.status === 'open' ? 'Review' : 'View'}
            <ArrowRightIcon aria-hidden="true" data-icon="inline-end" />
          </Link>
        </Button>
      ),
    },
  ]

  const emptyCopy =
    status === 'open'
      ? {
          title: 'No open reviews right now',
          description:
            'All flagged complaints have been reviewed. Check Decided or All for history.',
        }
      : {
          title: 'No review tasks found',
          description: 'Try switching the status filter or refreshing the queue.',
        }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to="/staff" className="text-sm text-primary underline underline-offset-4">
            Back to staff portal
          </Link>
          <h1 className="mt-2 text-2xl">Review queue</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Complaints awaiting human review. Possible hazards are prioritized at the top, followed
            by the oldest open items.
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
        <div
          role="group"
          aria-label="Filter review tasks by status"
          className="flex flex-wrap gap-2"
        >
          {STATUS_FILTERS.map((filter) => {
            const active = status === filter.value
            return (
              <Button
                key={filter.value}
                type="button"
                size="sm"
                variant={active ? 'default' : 'outline'}
                aria-pressed={active}
                onClick={() => updateFilter(filter.value, 1)}
              >
                {filter.label}
              </Button>
            )
          })}
        </div>
        {data ? (
          <p className="text-sm text-muted-foreground">
            {data.total} {data.total === 1 ? 'task' : 'tasks'}
          </p>
        ) : null}
      </div>

      {hazardCount > 0 ? (
        <Alert variant="danger" role="status">
          <AlertTriangleIcon aria-hidden="true" />
          <AlertTitle>
            {hazardCount} open {hazardCount === 1 ? 'complaint reports' : 'complaints report'} a
            possible safety hazard
          </AlertTitle>
          <AlertDescription>
            Possible hazards are pinned ahead of other open reviews so staff can inspect them first.
          </AlertDescription>
        </Alert>
      ) : null}

      {error ? (
        <ErrorState
          error={error}
          title="The review queue could not be loaded"
          onRetry={() => setRefreshTick((tick) => tick + 1)}
        />
      ) : (
        <>
          <DataTable
            caption="Staff review tasks"
            columns={columns}
            rows={rows}
            getRowId={(task) => task.id}
            loading={loading}
            emptyTitle={emptyCopy.title}
            emptyDescription={emptyCopy.description}
          />
          {data ? (
            <PaginationBar
              page={page}
              pageCount={Math.max(1, Math.ceil(data.total / PAGE_SIZE))}
              onPageChange={(next) => updateFilter(status, next)}
            />
          ) : null}
        </>
      )}
    </div>
  )
}
