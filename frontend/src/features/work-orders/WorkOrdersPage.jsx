import { priorityLabel } from '@/utils/priority'
import { ArrowRightIcon, RefreshCwIcon } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'

import { listWorkOrders } from '@/api/workOrders'
import { DataTable } from '@/components/common/DataTable'
import { PaginationBar } from '@/components/common/PaginationBar'
import { SelectField } from '@/components/common/SelectField'
import { StatusBadge } from '@/components/common/StatusBadge'
import { ErrorState } from '@/components/common/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/usePageTitle'
import { formatDateTime } from '@/utils/format'

const PAGE_SIZE = 20

const STATUS_FILTERS = [
  { value: 'ALL', label: 'All' },
  { value: 'OPEN', label: 'Open' },
  { value: 'IN_PROGRESS', label: 'In progress' },
  { value: 'COMPLETED', label: 'Completed' },
  { value: 'CANCELLED', label: 'Cancelled' },
]

const PRIORITY_OPTIONS = [
  { value: 'ALL', label: 'Any priority' },
  { value: 'critical', label: priorityLabel('critical') },
  { value: 'high', label: priorityLabel('high') },
  { value: 'medium', label: priorityLabel('medium') },
  { value: 'low', label: priorityLabel('low') },
]

const SORT_OPTIONS = [
  { value: 'newest', label: 'Newest first' },
  { value: 'oldest', label: 'Oldest first' },
  { value: 'priority', label: 'Highest priority first' },
]

const oneOf = (options, value, fallback) =>
  options.some((option) => option.value === value) ? value : fallback

const ALLOWED_STATUSES = new Set(STATUS_FILTERS.map((item) => item.value))

const TONE_CLASSES = {
  neutral: 'bg-tone-neutral text-tone-neutral-foreground',
  info: 'bg-tone-info text-tone-info-foreground',
  progress: 'bg-tone-progress text-tone-progress-foreground',
  warning: 'bg-tone-warning text-tone-warning-foreground',
  success: 'bg-tone-success text-tone-success-foreground',
  danger: 'bg-tone-danger text-tone-danger-foreground',
}

const WORK_ORDER_STATUS_META = {
  OPEN: { label: 'Open', tone: 'info' },
  IN_PROGRESS: { label: 'In progress', tone: 'progress' },
  COMPLETED: { label: 'Completed', tone: 'success' },
  CANCELLED: { label: 'Cancelled', tone: 'neutral' },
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

function WorkOrderStatusBadge({ status }) {
  const meta = WORK_ORDER_STATUS_META[status] ?? {
    label: formatCode(status) || 'Unknown',
    tone: 'neutral',
  }
  return <Badge className={TONE_CLASSES[meta.tone]}>{meta.label}</Badge>
}

function PriorityBadge({ level }) {
  if (!level) return null
  const tone = PRIORITY_TONES[level] ?? 'neutral'
  return <Badge className={TONE_CLASSES[tone]}>{priorityLabel(level)}</Badge>
}

export default function WorkOrdersPage() {
  usePageTitle('Work orders')
  const [params, setParams] = useSearchParams()
  const rawStatus = params.get('status') || 'ALL'
  const status = ALLOWED_STATUSES.has(rawStatus) ? rawStatus : 'ALL'
  const page = Math.max(1, Number(params.get('page')) || 1)
  const priority = oneOf(PRIORITY_OPTIONS, params.get('priority'), 'ALL')
  const sort = oneOf(SORT_OPTIONS, params.get('sort'), 'newest')
  const staffView = useLocation().pathname.startsWith('/staff')
  const basePath = staffView ? '/staff/work-orders' : '/officer/work-orders'
  const [refreshTick, setRefreshTick] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: null })

  const requestKey = `${status}:${priority}:${sort}:${page}:${refreshTick}`

  useEffect(() => {
    let active = true
    listWorkOrders({ status, priority, sort, page, pageSize: PAGE_SIZE })
      .then((data) => {
        if (active) setResult({ key: requestKey, data, error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [status, priority, sort, page, requestKey])

  const loading = result.key !== requestKey
  const data = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null
  const rows = data?.items ?? []

  function updateFilter(next) {
    setParams({ status, priority, sort, page: '1', ...next })
  }

  const columns = [
    {
      key: 'work_order',
      header: 'Work order',
      cell: (wo) => (
        <div className="flex min-w-56 flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <Link
              className="font-medium text-primary underline underline-offset-4"
              to={`${basePath}/${wo.id}`}
            >
              {wo.reference || `WO #${wo.id}`}
            </Link>
            <PriorityBadge level={wo.priority_level} />
          </div>
          {wo.title ? (
            <p className="font-medium whitespace-normal wrap-anywhere">{wo.title}</p>
          ) : null}
          {wo.summary ? (
            <p className="line-clamp-2 max-w-md text-sm whitespace-normal wrap-anywhere text-muted-foreground">
              {wo.summary}
            </p>
          ) : null}
        </div>
      ),
    },
    {
      key: 'complaint',
      header: 'Complaint',
      cell: (wo) => {
        const ref = wo.complaint_reference ?? wo.complaint?.reference ?? `#${wo.complaint_id}`
        const categoryName = wo.category_name ?? wo.category?.name ?? wo.complaint_category?.name
        return (
          <div className="flex flex-col gap-1 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{ref}</span>
              {wo.complaint_status ? <StatusBadge status={wo.complaint_status} /> : null}
            </div>
            {categoryName ? (
              <span className="text-xs text-muted-foreground">{categoryName}</span>
            ) : null}
            {wo.department_name || wo.department?.name ? (
              <span className="text-xs text-muted-foreground">
                {wo.department_name ?? wo.department?.name}
              </span>
            ) : null}
          </div>
        )
      },
    },
    {
      key: 'status',
      header: 'Status',
      cell: (wo) => <WorkOrderStatusBadge status={wo.status} />,
    },
    {
      key: 'created_at',
      header: 'Assigned',
      cell: (wo) => (
        <div className="flex flex-col gap-0.5 text-sm whitespace-nowrap">
          <span>{formatDateTime(wo.created_at)}</span>
          {wo.target_date ? (
            <span className="text-xs text-muted-foreground">Target: {wo.target_date}</span>
          ) : null}
          {wo.completed_at ? (
            <span className="text-xs text-muted-foreground">
              Completed {formatDateTime(wo.completed_at)}
            </span>
          ) : null}
        </div>
      ),
    },
    {
      key: 'action',
      header: 'Action',
      className: 'text-right',
      cell: (wo) => (
        <Button
          asChild
          size="sm"
          variant={wo.status === 'OPEN' || wo.status === 'IN_PROGRESS' ? 'default' : 'outline'}
        >
          <Link to={`${basePath}/${wo.id}`}>
            {wo.status === 'OPEN' || wo.status === 'IN_PROGRESS' ? 'Manage' : 'View'}
            <ArrowRightIcon aria-hidden="true" data-icon="inline-end" />
          </Link>
        </Button>
      ),
    },
  ]

  const emptyCopy =
    status === 'ALL'
      ? {
          title: 'No work orders yet',
          description: staffView
            ? 'Work orders for every department will appear here.'
            : 'Work orders assigned to your department will appear here.',
        }
      : {
          title: `No ${formatCode(status).toLowerCase()} work orders`,
          description: 'Try switching the status filter or refreshing the queue.',
        }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link
            to={staffView ? '/staff' : '/officer'}
            className="text-sm text-primary underline underline-offset-4"
          >
            Back to {staffView ? 'staff' : 'officer'} portal
          </Link>
          <h1 className="mt-2 text-2xl">Work orders</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {staffView
              ? 'Follow assigned work, correct priority or department, and close resolved complaints.'
              : 'Track assigned field work, review AI-suggested steps and policy citations, record notes, and complete or return work orders.'}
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
          aria-label="Filter work orders by status"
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
                onClick={() => updateFilter({ status: filter.value })}
              >
                {filter.label}
              </Button>
            )
          })}
        </div>
        {data ? (
          <p className="text-sm text-muted-foreground">
            {data.total} {data.total === 1 ? 'work order' : 'work orders'}
          </p>
        ) : null}
      </div>

      <div className="grid gap-4 sm:max-w-md sm:grid-cols-2">
        <SelectField
          label="Priority"
          options={PRIORITY_OPTIONS}
          value={priority}
          onValueChange={(value) => updateFilter({ priority: value })}
        />
        <SelectField
          label="Sort"
          options={SORT_OPTIONS}
          value={sort}
          onValueChange={(value) => updateFilter({ sort: value })}
        />
      </div>

      {error ? (
        <ErrorState
          error={error}
          title="Work orders could not be loaded"
          onRetry={() => setRefreshTick((tick) => tick + 1)}
        />
      ) : (
        <>
          <DataTable
            caption="Work orders"
            columns={columns}
            rows={rows}
            getRowId={(wo) => wo.id}
            loading={loading}
            emptyTitle={emptyCopy.title}
            emptyDescription={emptyCopy.description}
          />
          {data ? (
            <PaginationBar
              page={page}
              pageCount={Math.max(1, Math.ceil(data.total / PAGE_SIZE))}
              onPageChange={(next) => updateFilter({ page: String(next) })}
            />
          ) : null}
        </>
      )}
    </div>
  )
}
