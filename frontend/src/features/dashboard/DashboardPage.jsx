import { AlertCircleIcon, MapIcon, RefreshCwIcon, ShieldCheckIcon, TableIcon } from 'lucide-react'
import { useEffect, useId, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'

import { getDashboardAnalytics } from '@/api/analytics'
import { PIPELINE_STAGES_META } from '@/api/workflow'
import { StatusBadge } from '@/components/common/StatusBadge'
import { TextField } from '@/components/common/TextField'
import { EmptyState, ErrorState, LoadingState } from '@/components/common/states'
import { Alert, AlertDescription } from '@/components/ui/alert'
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
import { priorityLabel } from '@/utils/priority'
import { COMPLAINT_STATUSES, describeStatus } from '@/utils/status'

import { MeterList } from './components/MeterList'
import { StatTile } from './components/StatTile'
import { TrendChart } from './components/TrendChart'
import './dashboard.css'

function portalBackTarget(pathname) {
  if (pathname.startsWith('/officer')) return { to: '/officer', label: 'Back to officer portal' }
  if (pathname.startsWith('/staff')) return { to: '/staff', label: 'Back to staff portal' }
  return { to: '/admin', label: 'Back to administration' }
}

function formatHours(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return 'No data'
  const num = Number(value)
  return `${num.toFixed(1)} hrs`
}

function formatRate(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '0.0%'
  return `${(Number(value) * 100).toFixed(1)}%`
}

function formatLabel(value) {
  if (!value) return 'Unknown'
  return String(value)
    .replaceAll('_', ' ')
    .replace(/^\w/, (c) => c.toUpperCase())
}

// The backend does not promise an order, so lists are put in a meaningful one here: statuses in
// lifecycle order, priorities from P0 down, agents in the order they run. Unknown values go last.
const STATUS_ORDER = Object.keys(COMPLAINT_STATUSES)
const PRIORITY_ORDER = ['critical', 'high', 'medium', 'low']
const AGENT_ORDER = PIPELINE_STAGES_META.map((stage) => stage.agent)
const AGENT_NAMES = Object.fromEntries(
  PIPELINE_STAGES_META.map((stage) => [stage.agent, stage.shortTitle]),
)

function rankBy(order, value) {
  const index = order.indexOf(value)
  return index === -1 ? order.length : index
}

const byCountDesc = (a, b) => b.count - a.count || String(a.label).localeCompare(String(b.label))

// "Unassigned" (no department) is not a department, so it goes after the ranked ones.
const byDepartment = (a, b) =>
  (a.department_id === null) - (b.department_id === null) || byCountDesc(a, b)

function shareOf(count, total) {
  if (!total) return undefined
  return `(${Math.round((count / total) * 100)}%)`
}

// Every distribution bar is its share of all complaints, so a bar's length matches the
// percentage beside it, and bars in different cards can be compared.
function fractionOf(count, total) {
  return total ? (Number(count) || 0) / total : 0
}

// The analytics API reports complaints that have no priority yet as "unassigned".
function priorityRowLabel(level) {
  return level === 'unassigned' ? 'No priority set' : priorityLabel(level) || formatLabel(level)
}

function ChartCard({
  title,
  description,
  loading,
  rows,
  emptyTitle,
  emptyDescription,
  summaryText,
  tableCaption,
  columns,
  getRowKey,
  renderChart,
  chartIsText = false,
}) {
  const [showTable, setShowTable] = useState(false)
  const tableRegionId = useId()
  // A chart drawn as text (a meter list) is read directly, so the table is only added on request
  // and the summary is not needed. A drawn chart is hidden from screen readers and the summary
  // and table stand in for it.
  const tableInDocument = showTable || !chartIsText

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <CardTitle className="text-lg">{title}</CardTitle>
            <CardDescription>{description}</CardDescription>
          </div>
          {!loading && rows.length > 0 ? (
            <Button
              type="button"
              variant="outline"
              aria-expanded={showTable}
              aria-controls={tableRegionId}
              onClick={() => setShowTable((prev) => !prev)}
            >
              <TableIcon aria-hidden="true" data-icon="inline-start" />
              {showTable ? 'Hide data table' : 'Show data table'}
            </Button>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {loading ? (
          <LoadingState label={`Loading ${title.toLowerCase()}`} />
        ) : rows.length === 0 ? (
          <EmptyState title={emptyTitle} description={emptyDescription} />
        ) : (
          <>
            {chartIsText ? null : <p className="text-sm text-muted-foreground">{summaryText}</p>}
            {chartIsText ? (
              renderChart()
            ) : (
              <div className="h-64 w-full" aria-hidden="true">
                {renderChart()}
              </div>
            )}
            {/* Hidden, the table's scrolling wrapper must not scroll: browsers make a scrolling
                box a Tab stop, and focus would land on an invisible 1px element. */}
            <div
              id={tableRegionId}
              className={
                showTable
                  ? 'rounded-lg border'
                  : 'sr-only [&_[data-slot=table-container]]:overflow-visible'
              }
            >
              {tableInDocument ? (
                <Table>
                  <TableCaption className={showTable ? 'sr-only' : undefined}>
                    {tableCaption}
                  </TableCaption>
                  <TableHeader>
                    <TableRow>
                      {columns.map((col) => (
                        <TableHead key={col.key} scope="col" className={col.className}>
                          {col.header}
                        </TableHead>
                      ))}
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {rows.map((row) => (
                      <TableRow key={getRowKey(row)}>
                        {columns.map((col) => (
                          <TableCell key={col.key} className={col.className}>
                            {col.cell(row)}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              ) : null}
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}

const COUNT_COLUMNS = (header) => [
  { key: 'label', header, cell: (row) => row.label },
  { key: 'count', header: 'Complaints', className: 'text-right', cell: (row) => row.count },
]

export default function DashboardPage() {
  usePageTitle('Operations dashboard')
  const { pathname } = useLocation()
  const backTarget = portalBackTarget(pathname)

  const [draftFrom, setDraftFrom] = useState('')
  const [draftTo, setDraftTo] = useState('')
  const [appliedRange, setAppliedRange] = useState({ dateFrom: '', dateTo: '' })
  const [rangeError, setRangeError] = useState(null)
  const [refreshTick, setRefreshTick] = useState(0)
  const [result, setResult] = useState({ key: null, data: null, error: null })

  const requestKey = `${appliedRange.dateFrom}:${appliedRange.dateTo}:${refreshTick}`

  useEffect(() => {
    let active = true
    getDashboardAnalytics({
      dateFrom: appliedRange.dateFrom || undefined,
      dateTo: appliedRange.dateTo || undefined,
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
  }, [appliedRange.dateFrom, appliedRange.dateTo, requestKey])

  const loading = result.key !== requestKey
  // While a refresh or a new range loads, the last figures stay on screen (dimmed) rather than
  // the page blanking and jumping. An error is only shown for the current request.
  const data = result.data
  const error = loading ? null : result.error
  const firstLoad = loading && !data

  const total = data?.total_complaints ?? 0

  const statusRows = useMemo(
    () =>
      (data?.by_status ?? [])
        .map((item) => ({ ...item, label: describeStatus(item.status).label }))
        .sort((a, b) => rankBy(STATUS_ORDER, a.status) - rankBy(STATUS_ORDER, b.status)),
    [data],
  )

  const categoryRows = useMemo(
    () =>
      (data?.by_category ?? [])
        .map((item) => ({ ...item, label: item.category_name || 'Uncategorized' }))
        .sort(byCountDesc),
    [data],
  )

  const departmentRows = useMemo(
    () =>
      (data?.by_department ?? [])
        .map((item) => ({ ...item, label: item.department_name }))
        .sort(byDepartment),
    [data],
  )

  const priorityRows = useMemo(
    () =>
      [...(data?.by_priority ?? [])].sort(
        (a, b) =>
          rankBy(PRIORITY_ORDER, a.priority_level) - rankBy(PRIORITY_ORDER, b.priority_level),
      ),
    [data],
  )

  const dailyRows = useMemo(() => data?.daily_counts ?? [], [data])

  const dailySummary = useMemo(() => {
    if (dailyRows.length === 0) return 'No daily intake data in this range.'
    const sum = dailyRows.reduce((acc, item) => acc + (item.count ?? 0), 0)
    const first = dailyRows[0]?.date
    const last = dailyRows[dailyRows.length - 1]?.date
    return `${sum} complaints recorded across ${dailyRows.length} ${dailyRows.length === 1 ? 'day' : 'days'} (${first} to ${last}).`
  }, [dailyRows])

  function handleApplyFilter(event) {
    event.preventDefault()
    if (draftFrom && draftTo && draftFrom > draftTo) {
      setRangeError('From date must be on or before To date.')
      return
    }
    setRangeError(null)
    setAppliedRange({ dateFrom: draftFrom, dateTo: draftTo })
  }

  function handleClearFilter() {
    setDraftFrom('')
    setDraftTo('')
    setRangeError(null)
    setAppliedRange({ dateFrom: '', dateTo: '' })
  }

  const ai = data?.ai_oversight ?? null
  const agentRows = [...(ai?.overrides_by_agent ?? [])].sort(
    (a, b) => rankBy(AGENT_ORDER, a.agent) - rankBy(AGENT_ORDER, b.agent),
  )

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link
            to={backTarget.to}
            className="inline-flex min-h-11 items-center text-sm text-primary underline underline-offset-4"
          >
            {backTarget.label}
          </Link>
          <h1 className="mt-1 text-2xl">Operations dashboard</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Track complaint volume, open backlog, assignment and resolution times, and AI oversight
            metrics.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline">
            <Link to={`${backTarget.to}/map`}>
              <MapIcon aria-hidden="true" data-icon="inline-start" />
              Open complaint map
            </Link>
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={() => setRefreshTick((tick) => tick + 1)}
          >
            <RefreshCwIcon aria-hidden="true" data-icon="inline-start" />
            Refresh
          </Button>
        </div>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Date range filter</CardTitle>
          <CardDescription>
            Limit metrics and charts to complaints created within a specific date range.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleApplyFilter} noValidate className="flex flex-wrap items-end gap-4">
            <div className="w-full sm:w-48">
              <TextField
                label="From date"
                name="date_from"
                type="date"
                value={draftFrom}
                onChange={(event) => {
                  setDraftFrom(event.target.value)
                  setRangeError(null)
                }}
              />
            </div>
            <div className="w-full sm:w-48">
              <TextField
                label="To date"
                name="date_to"
                type="date"
                value={draftTo}
                onChange={(event) => {
                  setDraftTo(event.target.value)
                  setRangeError(null)
                }}
              />
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="submit">Apply range</Button>
              {appliedRange.dateFrom || appliedRange.dateTo || draftFrom || draftTo ? (
                <Button type="button" variant="outline" onClick={handleClearFilter}>
                  Clear
                </Button>
              ) : null}
            </div>
          </form>
          {rangeError ? (
            <Alert variant="danger" role="alert" className="mt-3">
              <AlertCircleIcon aria-hidden="true" />
              <AlertDescription>{rangeError}</AlertDescription>
            </Alert>
          ) : null}
        </CardContent>
      </Card>

      {error ? (
        <ErrorState
          error={error}
          title="Operations dashboard could not be loaded"
          onRetry={() => setRefreshTick((tick) => tick + 1)}
        />
      ) : firstLoad ? (
        <LoadingState label="Loading dashboard metrics" />
      ) : (
        <div className="dash-results" aria-busy={loading}>
          <section aria-labelledby="kpi-heading" className="flex flex-col gap-3">
            <h2 id="kpi-heading" className="text-lg">
              Key performance indicators
            </h2>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <StatTile
                title="Total complaints"
                value={total}
                countUp
                helper={
                  appliedRange.dateFrom || appliedRange.dateTo
                    ? 'Filtered date window'
                    : 'All recorded complaints in scope'
                }
              />
              <StatTile
                title="Open backlog"
                value={data?.open_backlog ?? 0}
                countUp
                helper="Complaints currently awaiting completion"
              />
              <StatTile
                title="Median assignment time"
                value={formatHours(data?.median_assignment_hours)}
                helper="Submission to work order assignment"
              />
              <StatTile
                title="Median resolution time"
                value={formatHours(data?.median_resolution_hours)}
                helper="Submission to resolution"
              />
            </div>
          </section>

          {data && total === 0 ? (
            <EmptyState
              title="No complaints in this range"
              description="Adjust or clear the date range filter to inspect complaints outside this window."
            />
          ) : (
            <div className="grid gap-6 lg:grid-cols-2">
              <ChartCard
                title="Status breakdown"
                description="Current distribution of complaints across lifecycle statuses."
                loading={false}
                rows={statusRows}
                emptyTitle="No status data"
                emptyDescription="No complaints match the selected date range."
                tableCaption="Complaint counts by lifecycle status"
                getRowKey={(row) => row.status}
                columns={COUNT_COLUMNS('Status')}
                chartIsText
                renderChart={() => (
                  <MeterList
                    label="Complaints by status"
                    rows={statusRows.map((row) => ({
                      key: row.status,
                      name: <StatusBadge status={row.status} />,
                      value: row.count,
                      detail: shareOf(row.count, total),
                      fraction: fractionOf(row.count, total),
                    }))}
                  />
                )}
              />

              <ChartCard
                title="Category breakdown"
                description="Complaints grouped by category, most reported first."
                loading={false}
                rows={categoryRows}
                emptyTitle="No category data"
                emptyDescription="No categorized complaints were found for this date range."
                tableCaption="Complaint counts by category"
                getRowKey={(row) => String(row.category_id ?? row.label)}
                columns={COUNT_COLUMNS('Category')}
                chartIsText
                renderChart={() => (
                  <MeterList
                    label="Complaints by category"
                    rows={categoryRows.map((row) => ({
                      key: String(row.category_id ?? row.label),
                      name: row.label,
                      value: row.count,
                      detail: shareOf(row.count, total),
                      fraction: fractionOf(row.count, total),
                    }))}
                  />
                )}
              />

              <div className="lg:col-span-2">
                <ChartCard
                  title="Daily complaint trend"
                  description="Complaints submitted per day during the selected time window."
                  loading={false}
                  rows={dailyRows}
                  emptyTitle="No trend data"
                  emptyDescription="No daily complaint counts are available for this date range."
                  summaryText={dailySummary}
                  tableCaption="Daily complaint counts"
                  getRowKey={(row) => row.date}
                  columns={[
                    { key: 'date', header: 'Date', cell: (row) => row.date },
                    {
                      key: 'count',
                      header: 'Complaints',
                      className: 'text-right',
                      cell: (row) => row.count,
                    },
                  ]}
                  renderChart={() => <TrendChart rows={dailyRows} />}
                />
              </div>

              {departmentRows.length > 0 ? (
                <Card>
                  <CardHeader>
                    <CardTitle className="text-lg">By department</CardTitle>
                    <CardDescription>
                      The department that holds each complaint now. Unassigned complaints have no
                      work order.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <MeterList
                      label="Complaints by department"
                      rows={departmentRows.map((row) => ({
                        key: String(row.department_id ?? 'none'),
                        name: row.label,
                        value: row.count,
                        detail: shareOf(row.count, total),
                        fraction: fractionOf(row.count, total),
                      }))}
                    />
                  </CardContent>
                </Card>
              ) : null}

              {priorityRows.length > 0 ? (
                <Card>
                  <CardHeader>
                    <CardTitle className="text-lg">Priority distribution</CardTitle>
                    <CardDescription>
                      Complaints grouped by their effective priority level, most urgent first.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <MeterList
                      label="Complaints by priority"
                      rows={priorityRows.map((row) => ({
                        key: row.priority_level,
                        name: priorityRowLabel(row.priority_level),
                        value: row.count,
                        detail: shareOf(row.count, total),
                        fraction: fractionOf(row.count, total),
                      }))}
                    />
                  </CardContent>
                </Card>
              ) : null}
            </div>
          )}

          <section aria-labelledby="ai-oversight-heading" className="flex flex-col gap-3">
            <div className="flex items-center gap-2">
              <ShieldCheckIcon aria-hidden="true" className="size-5 text-primary" />
              <h2 id="ai-oversight-heading" className="text-lg">
                AI oversight &amp; human review
              </h2>
            </div>
            {ai ? (
              <Card>
                <CardContent className="flex flex-col gap-6 pt-6">
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                    <StatTile
                      variant="inset"
                      title="Total workflow runs"
                      value={ai.total_runs ?? 0}
                    />
                    <StatTile
                      variant="inset"
                      title="Human review rate"
                      value={formatRate(ai.review_rate)}
                      meter={Number(ai.review_rate) || 0}
                      helper="Share of runs sent for staff review"
                    />
                    <StatTile
                      variant="inset"
                      title="Staff override rate"
                      value={formatRate(ai.override_rate)}
                      meter={Number(ai.override_rate) || 0}
                      helper={`${ai.override_count ?? 0} ${(ai.override_count ?? 0) === 1 ? 'complaint' : 'complaints'} with a staff change`}
                    />
                    <StatTile
                      variant="inset"
                      title="Returned work orders"
                      value={ai.returned_work_orders ?? 0}
                      helper="Sent back by department officers"
                    />
                  </div>

                  {agentRows.length > 0 ? (
                    <div>
                      <h3 className="mb-3 text-sm font-medium">Overrides by stage</h3>
                      <MeterList
                        label="Staff overrides by agent"
                        rows={agentRows.map((row) => ({
                          key: row.agent,
                          name: AGENT_NAMES[row.agent] ?? formatLabel(row.agent),
                          value: row.count,
                          detail: `(${formatRate(row.rate)})`,
                          fraction: Number(row.rate) || 0,
                        }))}
                      />
                    </div>
                  ) : (
                    <p className="text-sm text-muted-foreground">
                      No AI stage overrides recorded in this window.
                    </p>
                  )}
                </CardContent>
              </Card>
            ) : (
              <EmptyState
                title="No AI oversight metrics yet"
                description="Metrics will appear once complaint workflows have run."
              />
            )}
          </section>
        </div>
      )}
    </div>
  )
}
