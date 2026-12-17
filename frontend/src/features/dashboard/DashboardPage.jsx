import { priorityLabel } from '@/utils/priority'
import {
  ActivityIcon,
  AlertCircleIcon,
  BarChart3Icon,
  ClockIcon,
  FolderKanbanIcon,
  RefreshCwIcon,
  ShieldCheckIcon,
  TableIcon,
} from 'lucide-react'
import { useEffect, useId, useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { getDashboardAnalytics } from '@/api/analytics'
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
import { describeStatus } from '@/utils/status'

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

function KpiCard({ title, value, helper, icon: Icon }) {
  return (
    <Card className="relative overflow-hidden">
      <span aria-hidden="true" className="absolute inset-x-0 top-0 h-1 bg-signal" />
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between gap-2">
          <CardDescription className="text-sm font-medium text-foreground">{title}</CardDescription>
          {Icon ? (
            <span className="rounded-lg bg-accent p-2 text-accent-foreground">
              <Icon aria-hidden="true" className="size-4" />
            </span>
          ) : null}
        </div>
      </CardHeader>
      <CardContent>
        <p className="font-heading text-4xl font-bold tracking-tight tabular-nums">{value}</p>
        {helper ? <p className="mt-1 text-xs text-muted-foreground">{helper}</p> : null}
      </CardContent>
    </Card>
  )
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
}) {
  const [showTable, setShowTable] = useState(false)
  const tableRegionId = useId()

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
              size="sm"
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
            <p className="text-sm text-muted-foreground">{summaryText}</p>
            <div className="h-64 w-full" aria-hidden="true">
              {renderChart()}
            </div>
            <div id={tableRegionId} className={showTable ? 'rounded-lg border' : 'sr-only'}>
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
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}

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
  const data = result.key === requestKey ? result.data : null
  const error = result.key === requestKey ? result.error : null

  const statusRows = useMemo(
    () =>
      (data?.by_status ?? []).map((item) => ({
        ...item,
        label: describeStatus(item.status).label,
      })),
    [data],
  )

  const categoryRows = useMemo(
    () =>
      (data?.by_category ?? []).map((item) => ({
        ...item,
        label: item.category_name || 'Uncategorized',
      })),
    [data],
  )

  const dailyRows = useMemo(() => data?.daily_counts ?? [], [data])
  const priorityRows = useMemo(() => data?.by_priority ?? [], [data])

  const statusSummary = useMemo(() => {
    if (statusRows.length === 0) return 'No complaint status records in this range.'
    return statusRows.map((row) => `${row.label}: ${row.count}`).join(' · ')
  }, [statusRows])

  const categorySummary = useMemo(() => {
    if (categoryRows.length === 0) return 'No categorized complaints in this range.'
    return categoryRows.map((row) => `${row.label}: ${row.count}`).join(' · ')
  }, [categoryRows])

  const dailySummary = useMemo(() => {
    if (dailyRows.length === 0) return 'No daily intake data in this range.'
    const total = dailyRows.reduce((sum, item) => sum + (item.count ?? 0), 0)
    const first = dailyRows[0]?.date
    const last = dailyRows[dailyRows.length - 1]?.date
    return `${total} complaints recorded across ${dailyRows.length} ${dailyRows.length === 1 ? 'day' : 'days'} (${first} to ${last}).`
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

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to={backTarget.to} className="text-sm text-primary underline underline-offset-4">
            {backTarget.label}
          </Link>
          <h1 className="mt-2 text-2xl">Operations dashboard</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Track complaint volume, open backlog, assignment and resolution times, and AI oversight
            metrics.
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
      ) : (
        <>
          <section aria-labelledby="kpi-heading" className="flex flex-col gap-3">
            <h2 id="kpi-heading" className="text-lg">
              Key performance indicators
            </h2>
            {loading && !data ? (
              <LoadingState label="Loading dashboard metrics" />
            ) : (
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                <KpiCard
                  title="Total complaints"
                  value={data?.total_complaints ?? 0}
                  helper={
                    appliedRange.dateFrom || appliedRange.dateTo
                      ? 'Filtered date window'
                      : 'All recorded complaints in scope'
                  }
                  icon={FolderKanbanIcon}
                />
                <KpiCard
                  title="Open backlog"
                  value={data?.open_backlog ?? 0}
                  helper="Complaints currently awaiting completion"
                  icon={ActivityIcon}
                />
                <KpiCard
                  title="Median assignment time"
                  value={formatHours(data?.median_assignment_hours)}
                  helper="Submission to work order assignment"
                  icon={ClockIcon}
                />
                <KpiCard
                  title="Median resolution time"
                  value={formatHours(data?.median_resolution_hours)}
                  helper="Submission to resolution"
                  icon={BarChart3Icon}
                />
              </div>
            )}
          </section>

          {!loading && data && data.total_complaints === 0 ? (
            <EmptyState
              title="No complaints in this range"
              description="Adjust or clear the date range filter to inspect complaints outside this window."
            />
          ) : (
            <div className="grid gap-6 lg:grid-cols-2">
              <ChartCard
                title="Status breakdown"
                description="Current distribution of complaints across lifecycle statuses."
                loading={loading}
                rows={statusRows}
                emptyTitle="No status data"
                emptyDescription="No complaints match the selected date range."
                summaryText={statusSummary}
                tableCaption="Complaint counts by lifecycle status"
                getRowKey={(row) => row.status}
                columns={[
                  { key: 'label', header: 'Status', cell: (row) => row.label },
                  {
                    key: 'count',
                    header: 'Complaints',
                    className: 'text-right',
                    cell: (row) => row.count,
                  },
                ]}
                renderChart={() => (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={statusRows} margin={{ top: 8, right: 16, left: 0, bottom: 24 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis
                        dataKey="label"
                        tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
                        interval={0}
                        angle={-20}
                        textAnchor="end"
                        height={56}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
                      />
                      <Tooltip />
                      <Bar
                        dataKey="count"
                        name="Complaints"
                        fill="var(--chart-1)"
                        radius={[4, 4, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              />

              <ChartCard
                title="Category breakdown"
                description="Complaints grouped by category."
                loading={loading}
                rows={categoryRows}
                emptyTitle="No category data"
                emptyDescription="No categorized complaints were found for this date range."
                summaryText={categorySummary}
                tableCaption="Complaint counts by category"
                getRowKey={(row) => String(row.category_id ?? row.label)}
                columns={[
                  { key: 'label', header: 'Category', cell: (row) => row.label },
                  {
                    key: 'count',
                    header: 'Complaints',
                    className: 'text-right',
                    cell: (row) => row.count,
                  },
                ]}
                renderChart={() => (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={categoryRows}
                      margin={{ top: 8, right: 16, left: 0, bottom: 24 }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                      <XAxis
                        dataKey="label"
                        tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
                        interval={0}
                        angle={-15}
                        textAnchor="end"
                        height={52}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
                      />
                      <Tooltip />
                      <Bar
                        dataKey="count"
                        name="Complaints"
                        fill="var(--chart-1)"
                        radius={[4, 4, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                )}
              />

              <div className="lg:col-span-2">
                <ChartCard
                  title="Daily complaint trend"
                  description="Complaints submitted per day during the selected time window."
                  loading={loading}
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
                  renderChart={() => (
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={dailyRows}
                        margin={{ top: 8, right: 16, left: 0, bottom: 8 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" stroke="var(--chart-grid)" />
                        <XAxis
                          dataKey="date"
                          tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
                        />
                        <YAxis
                          allowDecimals={false}
                          tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
                        />
                        <Tooltip />
                        <Line
                          type="monotone"
                          dataKey="count"
                          name="Complaints"
                          stroke="var(--chart-1)"
                          strokeWidth={2}
                          dot={{ r: 3, fill: 'var(--chart-1)' }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  )}
                />
              </div>
            </div>
          )}

          {(data?.by_department ?? []).length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-lg">By department</CardTitle>
                <CardDescription>
                  The department that holds each complaint now. Unassigned complaints have no work
                  order.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="flex flex-wrap gap-3">
                  {data.by_department.map((item) => (
                    <li
                      key={item.department_id ?? 'none'}
                      className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm"
                    >
                      <span className="font-medium">{item.department_name}</span>
                      <Badge variant="secondary">{item.count}</Badge>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          ) : null}

          {priorityRows.length > 0 ? (
            <Card>
              <CardHeader>
                <CardTitle className="text-lg">Priority distribution</CardTitle>
                <CardDescription>
                  Complaints grouped by their effective priority level.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <div className="flex flex-wrap gap-3">
                  {priorityRows.map((item) => (
                    <div
                      key={item.priority_level}
                      className="flex items-center gap-2 rounded-md border px-3 py-2 text-sm"
                    >
                      <span className="font-medium">
                        {priorityLabel(item.priority_level) || formatLabel(item.priority_level)}
                      </span>
                      <Badge variant="secondary">{item.count}</Badge>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          ) : null}

          <section aria-labelledby="ai-oversight-heading" className="flex flex-col gap-3">
            <div className="flex items-center gap-2">
              <ShieldCheckIcon aria-hidden="true" className="size-5 text-primary" />
              <h2 id="ai-oversight-heading" className="text-lg">
                AI oversight &amp; human review
              </h2>
            </div>
            {loading && !ai ? (
              <LoadingState label="Loading AI oversight metrics" />
            ) : ai ? (
              <Card>
                <CardContent className="flex flex-col gap-4 pt-6">
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                    <div className="rounded-xl bg-muted/60 p-4">
                      <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
                        Total workflow runs
                      </p>
                      <p className="mt-1 font-heading text-3xl font-bold tabular-nums">
                        {ai.total_runs ?? 0}
                      </p>
                    </div>
                    <div className="rounded-xl bg-muted/60 p-4">
                      <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
                        Human review rate
                      </p>
                      <p className="mt-1 font-heading text-3xl font-bold tabular-nums">
                        {formatRate(ai.review_rate)}
                      </p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        Share of runs sent for staff review
                      </p>
                    </div>
                    <div className="rounded-xl bg-muted/60 p-4">
                      <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
                        Staff override rate
                      </p>
                      <p className="mt-1 font-heading text-3xl font-bold tabular-nums">
                        {formatRate(ai.override_rate)}
                      </p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        {ai.override_count ?? 0}{' '}
                        {(ai.override_count ?? 0) === 1 ? 'complaint' : 'complaints'} with a staff
                        change
                      </p>
                    </div>
                    <div className="rounded-xl bg-muted/60 p-4">
                      <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">
                        Returned work orders
                      </p>
                      <p className="mt-1 font-heading text-3xl font-bold tabular-nums">
                        {ai.returned_work_orders ?? 0}
                      </p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        Sent back by department officers
                      </p>
                    </div>
                  </div>

                  {(ai.overrides_by_agent ?? []).length > 0 ? (
                    <div>
                      <h3 className="mb-2 text-sm font-medium">Overrides by stage</h3>
                      <div className="flex flex-wrap gap-2">
                        {ai.overrides_by_agent.map((item) => (
                          <Badge key={item.agent} variant="outline" className="py-1">
                            {formatLabel(item.agent)}: {item.count} ({formatRate(item.rate)})
                          </Badge>
                        ))}
                      </div>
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
        </>
      )}
    </div>
  )
}
