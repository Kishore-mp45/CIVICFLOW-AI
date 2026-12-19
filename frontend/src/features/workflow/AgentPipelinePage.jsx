import { priorityLabel } from '@/utils/priority'
import { AlertTriangleIcon, RefreshCwIcon, SparklesIcon } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'

import { getComplaintWorkflowTrace, listWorkflowRuns } from '@/api/workflow'
import { StatusBadge } from '@/components/common/StatusBadge'
import { EmptyState, ErrorState, LoadingState } from '@/components/common/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { usePageTitle } from '@/hooks/usePageTitle'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'
import { reasonLabel } from '@/utils/reviewReasons'

import { AgentPipelineStepper } from './AgentPipelineStepper'

const PRIORITY_TONES = {
  low: 'bg-tone-neutral text-tone-neutral-foreground',
  medium: 'bg-tone-info text-tone-info-foreground',
  high: 'bg-tone-warning text-tone-warning-foreground',
  critical: 'bg-tone-danger text-tone-danger-foreground',
}

const RUN_STATUS_TONES = {
  completed: 'bg-tone-success text-tone-success-foreground',
  running: 'bg-tone-progress text-tone-progress-foreground',
  waiting: 'bg-tone-warning text-tone-warning-foreground',
  failed: 'bg-tone-danger text-tone-danger-foreground',
  pending: 'bg-tone-neutral text-tone-neutral-foreground',
}

function formatCode(value) {
  if (!value) return ''
  return String(value)
    .replaceAll('_', ' ')
    .replace(/^\w/, (c) => c.toUpperCase())
}

export default function AgentPipelinePage() {
  usePageTitle('5-Agent AI Pipeline')
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  const backPath = location.pathname.startsWith('/admin') ? '/admin' : '/staff'

  const [runsTick, setRunsTick] = useState(0)
  const [runsState, setRunsState] = useState({ loadedTick: -1, items: [], error: null })

  const initialComplaintIdParam = searchParams.get('complaintId')
  const [selectedComplaintId, setSelectedComplaintId] = useState(() =>
    initialComplaintIdParam ? Number(initialComplaintIdParam) : null,
  )

  const [traceTick, setTraceTick] = useState(0)
  const [traceState, setTraceState] = useState({ key: null, data: null, error: null })

  useEffect(() => {
    let active = true
    listWorkflowRuns()
      .then((data) => {
        if (!active) return
        const items = Array.isArray(data) ? data : (data?.items ?? [])
        setRunsState({ loadedTick: runsTick, items, error: null })
        setSelectedComplaintId((current) => {
          if (current && items.some((item) => item.complaint_id === current)) {
            return current
          }
          return items[0]?.complaint_id ?? null
        })
      })
      .catch((error) => {
        if (!active) return
        setRunsState((prev) => ({ ...prev, loadedTick: runsTick, error }))
      })
    return () => {
      active = false
    }
  }, [runsTick])

  const traceRequestKey = selectedComplaintId ? `${selectedComplaintId}:${traceTick}` : null

  useEffect(() => {
    if (!selectedComplaintId || !traceRequestKey) return undefined
    let active = true
    getComplaintWorkflowTrace(selectedComplaintId)
      .then((data) => {
        if (active) setTraceState({ key: traceRequestKey, data, error: null })
      })
      .catch((error) => {
        if (active) setTraceState({ key: traceRequestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [selectedComplaintId, traceRequestKey])

  const runs = runsState.items
  const runsLoading = runsState.loadedTick === -1
  const runsError = runsState.error

  const trace =
    selectedComplaintId && traceState.data?.complaint_id === selectedComplaintId
      ? traceState.data
      : null
  const traceError = traceRequestKey && traceState.key === traceRequestKey ? traceState.error : null
  const traceLoading = Boolean(selectedComplaintId) && traceState.key !== traceRequestKey && !trace

  const refreshRunsQuietly = useCallback(() => {
    listWorkflowRuns()
      .then((data) => {
        const items = Array.isArray(data) ? data : (data?.items ?? [])
        setRunsState({ loadedTick: runsTick, items, error: null })
      })
      .catch(() => {
        // Keep current runs visible on background refresh failure.
      })
  }, [runsTick])

  useEffect(() => {
    if (!selectedComplaintId || trace?.run_status !== 'running') return undefined
    const intervalId = setInterval(() => {
      getComplaintWorkflowTrace(selectedComplaintId)
        .then((data) => {
          setTraceState((prev) => ({ ...prev, key: traceRequestKey, data, error: null }))
        })
        .catch(() => {
          // Non-blocking polling failure.
        })
      refreshRunsQuietly()
    }, 3000)
    return () => clearInterval(intervalId)
  }, [selectedComplaintId, trace?.run_status, traceRequestKey, refreshRunsQuietly])

  function handleSelectComplaint(complaintId) {
    setSelectedComplaintId(complaintId)
    const nextParams = new URLSearchParams(searchParams)
    nextParams.set('complaintId', String(complaintId))
    setSearchParams(nextParams, { replace: true })
  }

  function handleRefreshAll() {
    setRunsTick((tick) => tick + 1)
    if (selectedComplaintId) setTraceTick((tick) => tick + 1)
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to={backPath} className="text-sm text-primary underline underline-offset-4">
            Back to {backPath === '/admin' ? 'administration' : 'staff portal'}
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2.5">
            <SparklesIcon aria-hidden="true" className="size-6 text-primary" />
            <h1 className="text-2xl">5-Agent Sequential AI Pipeline</h1>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Follow one complaint through the five agents: what each one read, checked and decided,
            and where the complaint went next.
          </p>
        </div>

        <Button type="button" variant="outline" onClick={handleRefreshAll} disabled={runsLoading}>
          <RefreshCwIcon aria-hidden="true" className={cn(runsLoading && 'animate-spin')} />
          Refresh
        </Button>
      </div>

      {runsError && runs.length === 0 ? (
        <ErrorState
          error={runsError}
          title="Workflow runs could not be loaded"
          onRetry={handleRefreshAll}
        />
      ) : runsLoading ? (
        <LoadingState label="Loading workflow runs" />
      ) : runs.length === 0 ? (
        <EmptyState
          title="No workflow runs yet"
          description="The agents start when a citizen sends a complaint. Their work then shows here."
        />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[320px_minmax(0,1fr)]">
          <Card className="h-fit lg:sticky lg:top-6">
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between gap-2">
                <CardTitle className="text-base">Complaint runs</CardTitle>
                <Badge variant="secondary">{runs.length}</Badge>
              </div>
              <CardDescription>Select a complaint to see what the agents did.</CardDescription>
            </CardHeader>
            <CardContent className="flex max-h-[min(40rem,calc(100dvh-11rem))] flex-col gap-2 overflow-y-auto">
              {runs.map((run) => {
                const isSelected = run.complaint_id === selectedComplaintId
                const completedCount = Number(run.completed_agents ?? 0)
                return (
                  <button
                    key={`${run.id}:${run.complaint_id}`}
                    type="button"
                    onClick={() => handleSelectComplaint(run.complaint_id)}
                    aria-current={isSelected ? 'true' : undefined}
                    className={cn(
                      'flex flex-col gap-2 rounded-lg border p-3 text-left transition-colors',
                      isSelected
                        ? 'border-primary bg-secondary/40 ring-2 ring-primary/20'
                        : 'bg-card hover:bg-muted/40',
                    )}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <span className="text-sm font-semibold">{run.complaint_reference}</span>
                      <StatusBadge status={run.complaint_status} />
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 text-xs">
                      {run.category_name ? (
                        <Badge variant="outline">{run.category_name}</Badge>
                      ) : null}
                      {run.priority_level ? (
                        <Badge className={PRIORITY_TONES[run.priority_level] ?? ''}>
                          {priorityLabel(run.priority_level)}
                        </Badge>
                      ) : null}
                    </div>

                    <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
                      <span>{completedCount}/5 agents completed</span>
                      <Badge
                        className={cn(
                          'text-[11px]',
                          RUN_STATUS_TONES[run.status] ?? RUN_STATUS_TONES.pending,
                        )}
                      >
                        {formatCode(run.status)}
                      </Badge>
                    </div>

                    <div
                      aria-hidden="true"
                      className="grid grid-cols-5 gap-1 pt-0.5"
                      title={`${completedCount} of 5 agents completed`}
                    >
                      {[1, 2, 3, 4, 5].map((step) => (
                        <span
                          key={step}
                          className={cn(
                            'h-1.5 rounded-full',
                            step <= completedCount ? 'bg-primary' : 'bg-muted',
                          )}
                        />
                      ))}
                    </div>

                    {run.created_at ? (
                      <span className="text-[11px] text-muted-foreground">
                        {formatDateTime(run.created_at)}
                      </span>
                    ) : null}
                  </button>
                )
              })}
            </CardContent>
          </Card>

          <div className="flex min-w-0 flex-col gap-5">
            {traceError && !trace ? (
              <ErrorState
                error={traceError}
                title="Pipeline trace could not be loaded"
                onRetry={() => setTraceTick((tick) => tick + 1)}
              />
            ) : traceLoading ? (
              <LoadingState label="Loading 5-agent trace" />
            ) : trace ? (
              <>
                <Card>
                  <CardHeader>
                    <div className="flex flex-wrap items-center gap-2">
                      <CardTitle className="text-xl">{trace.complaint_reference}</CardTitle>
                      <StatusBadge status={trace.complaint_status} />
                      {trace.priority_level ? (
                        <Badge className={PRIORITY_TONES[trace.priority_level] ?? ''}>
                          {priorityLabel(trace.priority_level)}
                          {trace.priority_score != null
                            ? ` (${Number(trace.priority_score).toFixed(0)}/100)`
                            : ''}
                        </Badge>
                      ) : null}
                      {trace.run_status ? (
                        <Badge
                          className={RUN_STATUS_TONES[trace.run_status] ?? RUN_STATUS_TONES.pending}
                        >
                          Run: {formatCode(trace.run_status)}
                        </Badge>
                      ) : null}
                    </div>

                    <CardDescription>
                      {trace.workflow_run_id
                        ? `Workflow run #${trace.workflow_run_id}`
                        : 'No workflow run recorded yet'}
                      {trace.graph_version ? ` · Graph ${trace.graph_version}` : ''}
                      {trace.current_step
                        ? ` · Current step: ${formatCode(trace.current_step)}`
                        : ''}
                    </CardDescription>
                  </CardHeader>

                  <CardContent className="flex flex-col gap-3">
                    {trace.description ? (
                      <p className="text-sm whitespace-pre-wrap wrap-anywhere text-foreground">
                        {trace.description}
                      </p>
                    ) : null}

                    {Array.isArray(trace.review_reasons) && trace.review_reasons.length > 0 ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground">
                          <AlertTriangleIcon aria-hidden="true" className="size-3.5 text-saffron" />
                          Review flags:
                        </span>
                        {trace.review_reasons.map((reason) => (
                          <Badge
                            key={reason}
                            className={
                              reason === 'possible_hazard'
                                ? 'bg-tone-danger text-tone-danger-foreground'
                                : 'bg-tone-warning text-tone-warning-foreground'
                            }
                          >
                            {reasonLabel(reason)}
                          </Badge>
                        ))}
                      </div>
                    ) : null}
                  </CardContent>
                </Card>

                <AgentPipelineStepper
                  key={trace.complaint_id}
                  stages={trace.stages ?? []}
                  defaultOpen
                />
              </>
            ) : (
              <EmptyState
                title="Select a complaint run"
                description="Choose a complaint from the list to inspect its 5-agent sequential pipeline."
              />
            )}
          </div>
        </div>
      )}
    </div>
  )
}
