import { priorityLabel } from '@/utils/priority'
import {
  ArrowDownIcon,
  ArrowRightIcon,
  BotIcon,
  CheckCircle2Icon,
  ChevronDownIcon,
  ChevronUpIcon,
  CircleAlertIcon,
  CircleDashedIcon,
  ClockIcon,
  CpuIcon,
  PauseCircleIcon,
} from 'lucide-react'
import { Fragment, useState } from 'react'

import { PIPELINE_STAGES_META } from '@/api/workflow'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Spinner } from '@/components/ui/spinner'
import { cn } from '@/lib/utils'

const STATUS_CONFIG = {
  completed: {
    label: 'Completed',
    badgeClass: 'bg-tone-success text-tone-success-foreground',
    cardClass: 'border-tone-success-foreground/25 bg-card',
    iconBgClass: 'bg-tone-success text-tone-success-foreground',
    connectorClass: 'text-tone-success-foreground',
    Icon: CheckCircle2Icon,
  },
  running: {
    label: 'Running',
    badgeClass: 'bg-tone-progress text-tone-progress-foreground',
    cardClass: 'border-primary ring-2 ring-primary/25 bg-secondary/20',
    iconBgClass: 'bg-tone-progress text-tone-progress-foreground',
    connectorClass: 'text-primary',
    Icon: null,
  },
  waiting: {
    label: 'Waiting',
    badgeClass: 'bg-tone-warning text-tone-warning-foreground',
    cardClass: 'border-tone-warning-foreground/30 bg-card',
    iconBgClass: 'bg-tone-warning text-tone-warning-foreground',
    connectorClass: 'text-tone-warning-foreground',
    Icon: PauseCircleIcon,
  },
  failed: {
    label: 'Failed',
    badgeClass: 'bg-tone-danger text-tone-danger-foreground',
    cardClass: 'border-destructive/50 bg-card',
    iconBgClass: 'bg-tone-danger text-tone-danger-foreground',
    connectorClass: 'text-destructive',
    Icon: CircleAlertIcon,
  },
  pending: {
    label: 'Pending',
    badgeClass: 'bg-tone-neutral text-tone-neutral-foreground',
    cardClass: 'border-border bg-muted/20 opacity-85',
    iconBgClass: 'bg-tone-neutral text-tone-neutral-foreground',
    connectorClass: 'text-muted-foreground/50',
    Icon: CircleDashedIcon,
  },
}

function formatCode(value) {
  if (!value) return ''
  return String(value)
    .replaceAll('_', ' ')
    .replace(/^\w/, (c) => c.toUpperCase())
}

function formatConfidence(value) {
  if (typeof value !== 'number' || Number.isNaN(value)) return null
  return `${Math.round(value * 100)}%`
}

function formatTokens(inputTokens, outputTokens) {
  const hasIn = typeof inputTokens === 'number'
  const hasOut = typeof outputTokens === 'number'
  if (!hasIn && !hasOut) return null
  if (hasIn && hasOut) return `${inputTokens} in / ${outputTokens} out`
  return `${hasIn ? inputTokens : outputTokens} tok`
}

function resolveDisplayStage(meta, rawStage, animatedStep) {
  const base = {
    agent: meta.agent,
    step_number: meta.step_number,
    title: rawStage?.title || meta.title,
    description: rawStage?.description || meta.description,
    status: rawStage?.status || 'pending',
    attempt: rawStage?.attempt ?? null,
    model: rawStage?.model ?? null,
    prompt_version: rawStage?.prompt_version ?? null,
    duration_ms: rawStage?.duration_ms ?? null,
    input_tokens: rawStage?.input_tokens ?? null,
    output_tokens: rawStage?.output_tokens ?? null,
    output: rawStage?.output ?? null,
    error: rawStage?.error ?? null,
    created_at: rawStage?.created_at ?? null,
  }

  if (typeof animatedStep === 'number' && animatedStep >= 1 && animatedStep <= 5) {
    if (meta.step_number === animatedStep) {
      return {
        ...base,
        status: 'running',
        output: null,
        error: null,
      }
    }
    if (meta.step_number > animatedStep) {
      return {
        ...base,
        status: 'pending',
        model: null,
        duration_ms: null,
        input_tokens: null,
        output_tokens: null,
        output: null,
        error: null,
      }
    }
    if (meta.step_number < animatedStep && base.status === 'pending') {
      return {
        ...base,
        status: 'completed',
      }
    }
  }

  return base
}

function StageStructuredSummary({ agent, output }) {
  if (!output || typeof output !== 'object') {
    return <p className="text-sm text-muted-foreground">No structured output recorded yet.</p>
  }

  const confidence = formatConfidence(output.confidence)

  if (agent === 'complaint') {
    return (
      <div className="flex flex-col gap-2 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          {output.category_name ? (
            <Badge variant="secondary">Category: {output.category_name}</Badge>
          ) : null}
          {confidence ? <Badge variant="outline">Confidence: {confidence}</Badge> : null}
          {output.possible_multiple_issues ? (
            <Badge className="bg-tone-warning text-tone-warning-foreground">Multiple issues</Badge>
          ) : null}
        </div>
        {output.summary ? <p className="text-foreground">{output.summary}</p> : null}
        {Array.isArray(output.hazard_indicators) && output.hazard_indicators.length > 0 ? (
          <p className="text-xs text-destructive">
            <span className="font-semibold">Hazard indicators:</span>{' '}
            {output.hazard_indicators.join(', ')}
          </p>
        ) : null}
        {Array.isArray(output.details) && output.details.length > 0 ? (
          <ul className="list-disc pl-5 text-xs text-muted-foreground">
            {output.details.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        ) : null}
      </div>
    )
  }

  if (agent === 'verification') {
    return (
      <div className="flex flex-col gap-2 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          {typeof output.is_complete === 'boolean' ? (
            <Badge
              className={
                output.is_complete
                  ? 'bg-tone-success text-tone-success-foreground'
                  : 'bg-tone-warning text-tone-warning-foreground'
              }
            >
              {output.is_complete ? 'Complete submission' : 'Missing details'}
            </Badge>
          ) : null}
          {output.jurisdiction_status ? (
            <Badge variant="outline">Jurisdiction: {formatCode(output.jurisdiction_status)}</Badge>
          ) : null}
          {output.area_name ? <Badge variant="secondary">Area: {output.area_name}</Badge> : null}
          {confidence ? <Badge variant="outline">Confidence: {confidence}</Badge> : null}
        </div>
        {output.jurisdiction_message ? (
          <p className="text-xs text-muted-foreground">{output.jurisdiction_message}</p>
        ) : null}
        {Array.isArray(output.missing_details) && output.missing_details.length > 0 ? (
          <p className="text-xs text-foreground">
            <span className="font-semibold">Missing details:</span>{' '}
            {output.missing_details.join(', ')}
          </p>
        ) : null}
        {Array.isArray(output.possible_duplicate_ids) &&
        output.possible_duplicate_ids.length > 0 ? (
          <p className="text-xs text-foreground">
            <span className="font-semibold">Possible duplicate IDs:</span>{' '}
            {output.possible_duplicate_ids.map((id) => `#${id}`).join(', ')}
          </p>
        ) : null}
        {output.citizen_question ? (
          <p className="text-xs text-muted-foreground">
            <span className="font-semibold text-foreground">Citizen question:</span>{' '}
            {output.citizen_question}
          </p>
        ) : null}
      </div>
    )
  }

  if (agent === 'prioritization') {
    const rawRatings = output.factor_ratings ?? output.factors ?? {}
    const entries = Object.entries(rawRatings)
    return (
      <div className="flex flex-col gap-2 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          {output.priority_level || output.level ? (
            <Badge variant="secondary">
              Priority: {priorityLabel(output.priority_level ?? output.level)}
            </Badge>
          ) : null}
          {output.score != null ? (
            <Badge variant="outline">Score: {Number(output.score).toFixed(1)}/100</Badge>
          ) : null}
          {confidence ? <Badge variant="outline">Confidence: {confidence}</Badge> : null}
        </div>
        {entries.length > 0 ? (
          <div className="grid gap-1.5 sm:grid-cols-2">
            {entries.map(([key, val]) => (
              <div key={key} className="rounded border bg-muted/20 px-2.5 py-1.5 text-xs">
                <div className="flex items-center justify-between gap-2 font-medium">
                  <span>{formatCode(key)}</span>
                  {val?.rating ? <Badge variant="outline">{formatCode(val.rating)}</Badge> : null}
                </div>
                {val?.reason ? <p className="mt-0.5 text-muted-foreground">{val.reason}</p> : null}
              </div>
            ))}
          </div>
        ) : null}
      </div>
    )
  }

  if (agent === 'department') {
    return (
      <div className="flex flex-col gap-2 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          {output.department_name || output.department_id != null ? (
            <Badge variant="secondary">
              Department: {output.department_name || `#${output.department_id}`}
            </Badge>
          ) : (
            <Badge className="bg-tone-warning text-tone-warning-foreground">
              No department matched
            </Badge>
          )}
          {confidence ? <Badge variant="outline">Confidence: {confidence}</Badge> : null}
          {Array.isArray(output.cited_chunk_ids) && output.cited_chunk_ids.length > 0 ? (
            <Badge variant="outline">{output.cited_chunk_ids.length} policy citation(s)</Badge>
          ) : null}
        </div>
        {output.reason ? <p className="text-foreground">{output.reason}</p> : null}
      </div>
    )
  }

  if (agent === 'resolution') {
    return (
      <div className="flex flex-col gap-2 text-sm">
        <div className="flex flex-wrap items-center gap-2">
          {output.title ? <Badge variant="secondary">{output.title}</Badge> : null}
          {confidence ? <Badge variant="outline">Confidence: {confidence}</Badge> : null}
        </div>
        {output.summary ? <p className="text-foreground">{output.summary}</p> : null}
        {Array.isArray(output.recommended_actions) && output.recommended_actions.length > 0 ? (
          <ul className="list-disc pl-5 text-xs text-muted-foreground">
            {output.recommended_actions.map((item, idx) => {
              const text = typeof item === 'string' ? item : item?.action
              return <li key={idx}>{text}</li>
            })}
          </ul>
        ) : null}
      </div>
    )
  }

  return null
}

/**
 * Sequential 5-agent flowchart component (`Complaint -> Verification -> Prioritization ->
 * Department -> Resolution`) with live animation support and expandable per-agent outputs.
 */
export function AgentPipelineStepper({
  stages = [],
  animatedStep = null,
  title = '5-Agent Sequential AI Pipeline',
  description = 'Each complaint passes sequentially through five specialized agents with persisted trace outputs.',
  className,
}) {
  const [expandedAgents, setExpandedAgents] = useState(() => new Set())
  const [showRawJsonByAgent, setShowRawJsonByAgent] = useState(() => new Set())

  const stageByAgent = new Map(stages.map((item) => [item.agent, item]))
  const displayStages = PIPELINE_STAGES_META.map((meta) =>
    resolveDisplayStage(meta, stageByAgent.get(meta.agent), animatedStep),
  )

  const completedCount = displayStages.filter((stage) => stage.status === 'completed').length
  const anyInspectable = displayStages.some((stage) => stage.output || stage.error)
  const allExpanded =
    anyInspectable &&
    displayStages
      .filter((stage) => stage.output || stage.error)
      .every((stage) => expandedAgents.has(stage.agent))

  function toggleExpanded(agent) {
    setExpandedAgents((prev) => {
      const next = new Set(prev)
      if (next.has(agent)) next.delete(agent)
      else next.add(agent)
      return next
    })
  }

  function toggleExpandAll() {
    if (allExpanded) {
      setExpandedAgents(new Set())
      return
    }
    setExpandedAgents(
      new Set(
        displayStages.filter((stage) => stage.output || stage.error).map((stage) => stage.agent),
      ),
    )
  }

  function toggleRawJson(agent) {
    setShowRawJsonByAgent((prev) => {
      const next = new Set(prev)
      if (next.has(agent)) next.delete(agent)
      else next.add(agent)
      return next
    })
  }

  const expandedStages = displayStages.filter(
    (stage) => expandedAgents.has(stage.agent) && (stage.output || stage.error),
  )

  return (
    <Card className={cn('overflow-hidden', className)}>
      <CardHeader className="pb-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <div className="mt-0.5 flex size-8 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
              <BotIcon aria-hidden="true" className="size-4" />
            </div>
            <div>
              <CardTitle className="text-base">{title}</CardTitle>
              {description ? <CardDescription>{description}</CardDescription> : null}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline" className="font-medium">
              {completedCount}/5 agents completed
            </Badge>
            {anyInspectable ? (
              <Button type="button" variant="outline" size="sm" onClick={toggleExpandAll}>
                {allExpanded ? 'Collapse outputs' : 'Expand all outputs'}
              </Button>
            ) : null}
          </div>
        </div>
      </CardHeader>

      <CardContent className="flex flex-col gap-4">
        <div
          role="list"
          aria-label="5-Agent sequential execution pipeline"
          className="flex flex-col items-stretch gap-2 lg:flex-row lg:items-stretch lg:gap-1.5"
        >
          {displayStages.map((stage, index) => {
            const config = STATUS_CONFIG[stage.status] ?? STATUS_CONFIG.pending
            const StatusIcon = config.Icon
            const tokensLabel = formatTokens(stage.input_tokens, stage.output_tokens)
            const hasDetails = Boolean(stage.output || stage.error)
            const isExpanded = expandedAgents.has(stage.agent) && hasDetails

            return (
              <Fragment key={stage.agent}>
                <div
                  role="listitem"
                  aria-current={stage.status === 'running' ? 'step' : undefined}
                  className={cn(
                    'flex flex-1 flex-col justify-between gap-3 rounded-lg border p-3 transition-all',
                    config.cardClass,
                  )}
                >
                  <div className="flex flex-col gap-2">
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={cn(
                          'inline-flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold',
                          config.iconBgClass,
                        )}
                      >
                        {stage.status === 'running' ? (
                          <Spinner aria-hidden="true" role="presentation" className="size-3.5" />
                        ) : StatusIcon ? (
                          <StatusIcon aria-hidden="true" className="size-3.5" />
                        ) : (
                          stage.step_number
                        )}
                      </span>
                      <Badge className={cn('text-[11px]', config.badgeClass)}>{config.label}</Badge>
                    </div>

                    <div>
                      <h3 className="text-sm font-semibold leading-snug">{stage.title}</h3>
                      <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                        {stage.description}
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-col gap-2 border-t pt-2 text-[11px] text-muted-foreground">
                    <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                      {stage.model ? (
                        <span className="inline-flex items-center gap-1 font-medium text-foreground">
                          <CpuIcon aria-hidden="true" className="size-3 shrink-0 text-primary" />
                          <span className="max-w-32 truncate" title={stage.model}>
                            {stage.model}
                          </span>
                        </span>
                      ) : null}
                      {stage.duration_ms != null ? (
                        <span className="inline-flex items-center gap-1">
                          <ClockIcon aria-hidden="true" className="size-3 shrink-0" />
                          {stage.duration_ms} ms
                        </span>
                      ) : null}
                      {tokensLabel ? <span>{tokensLabel}</span> : null}
                      {!stage.model && stage.duration_ms == null && !tokensLabel ? (
                        <span>
                          {stage.status === 'running'
                            ? 'Executing agent…'
                            : stage.status === 'waiting'
                              ? 'Paused for review'
                              : 'Queued'}
                        </span>
                      ) : null}
                    </div>

                    {stage.error ? (
                      <p className="line-clamp-2 text-destructive" title={stage.error}>
                        {stage.error}
                      </p>
                    ) : null}

                    {hasDetails ? (
                      <button
                        type="button"
                        aria-expanded={isExpanded}
                        onClick={() => toggleExpanded(stage.agent)}
                        className="inline-flex items-center justify-between gap-1 rounded border bg-background px-2 py-1 text-xs font-medium text-primary transition-colors hover:bg-muted/60"
                      >
                        <span>{isExpanded ? 'Hide output' : 'Inspect output'}</span>
                        {isExpanded ? (
                          <ChevronUpIcon aria-hidden="true" className="size-3.5" />
                        ) : (
                          <ChevronDownIcon aria-hidden="true" className="size-3.5" />
                        )}
                      </button>
                    ) : null}
                  </div>
                </div>

                {index < displayStages.length - 1 ? (
                  <div
                    aria-hidden="true"
                    className={cn(
                      'flex shrink-0 items-center justify-center py-0.5 lg:px-0.5 lg:py-0',
                      config.connectorClass,
                    )}
                  >
                    <ArrowRightIcon className="hidden size-4 lg:block" />
                    <ArrowDownIcon className="size-4 lg:hidden" />
                  </div>
                ) : null}
              </Fragment>
            )
          })}
        </div>

        {expandedStages.length > 0 ? (
          <div className="flex flex-col gap-3 border-t pt-4">
            <h4 className="text-sm font-semibold">Expanded agent step outputs</h4>
            {expandedStages.map((stage) => {
              const config = STATUS_CONFIG[stage.status] ?? STATUS_CONFIG.pending
              const showJson = showRawJsonByAgent.has(stage.agent)
              return (
                <div
                  key={stage.agent}
                  className="flex flex-col gap-3 rounded-lg border bg-card p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold">{stage.title}</span>
                      <Badge className={config.badgeClass}>{config.label}</Badge>
                      {stage.attempt != null ? (
                        <Badge variant="outline">Attempt {stage.attempt}</Badge>
                      ) : null}
                      {stage.prompt_version ? (
                        <Badge variant="outline">{stage.prompt_version}</Badge>
                      ) : null}
                    </div>
                    <div className="flex items-center gap-2">
                      {stage.output ? (
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => toggleRawJson(stage.agent)}
                        >
                          {showJson ? 'Hide raw JSON' : 'View raw JSON'}
                        </Button>
                      ) : null}
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => toggleExpanded(stage.agent)}
                      >
                        Close
                      </Button>
                    </div>
                  </div>

                  {stage.error ? (
                    <div className="rounded-md border border-destructive/40 bg-tone-danger/30 p-2.5 text-xs text-tone-danger-foreground">
                      <span className="font-semibold">Error:</span> {stage.error}
                    </div>
                  ) : null}

                  <StageStructuredSummary agent={stage.agent} output={stage.output} />

                  {showJson && stage.output ? (
                    <pre className="overflow-x-auto rounded-md border bg-muted/40 p-3 text-xs">
                      {JSON.stringify(stage.output, null, 2)}
                    </pre>
                  ) : null}
                </div>
              )
            })}
          </div>
        ) : null}
      </CardContent>
    </Card>
  )
}
