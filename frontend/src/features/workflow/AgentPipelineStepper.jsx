import { ChevronDownIcon } from 'lucide-react'
import { useId, useState } from 'react'

import { PIPELINE_STAGES_META } from '@/api/workflow'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'
import { priorityLabel } from '@/utils/priority'
import { reasonLabel } from '@/utils/reviewReasons'
import { TONE_CLASSES } from '@/utils/tones'

const STATUSES = {
  completed: { label: 'Completed', tone: 'success' },
  running: { label: 'Running', tone: 'progress', note: 'Working on this complaint now.' },
  waiting: {
    label: 'Waiting',
    tone: 'warning',
    note: 'Starts after the staff review or the citizen’s reply.',
  },
  failed: { label: 'Failed', tone: 'danger' },
  pending: { label: 'Not run', tone: 'neutral', note: 'Has not worked on this complaint.' },
}

// Texts longer than this start shortened, so three agents reading one letter stay readable.
const SHORT_TEXT_CHARS = 240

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

/** Where the rules sent the complaint after an agent: a sentence, and a note if there is one. */
function describeNext({ action, reasons = [], detail }, stepNumber) {
  const note = detail ? detail[0].toUpperCase() + detail.slice(1) : null
  if (action === 'request_info') return ['Paused to ask the citizen a question.', note]
  if (action === 'review') {
    const why = reasons.map(reasonLabel).join(', ')
    return [why ? `Sent to staff for review: ${why}.` : 'Sent to staff for review.', note]
  }
  if (action === 'create_work_order') return ['Went on to create the work order.', null]
  const following = PIPELINE_STAGES_META[stepNumber] // steps are numbered from one
  return [following ? `Continued to the ${following.shortTitle}.` : 'Continued.', null]
}

function LongText({ text }) {
  const [full, setFull] = useState(false)
  if (text.length <= SHORT_TEXT_CHARS) {
    return <p className="break-words whitespace-pre-line">{text}</p>
  }
  return (
    <p className="break-words whitespace-pre-line">
      {full ? text : `${text.slice(0, SHORT_TEXT_CHARS).replace(/\s+\S*$/, '')}…`}{' '}
      <button
        type="button"
        aria-expanded={full}
        onClick={() => setFull(!full)}
        className="text-primary underline underline-offset-4"
      >
        {full ? 'Show less' : 'Show more'}
      </button>
    </p>
  )
}

function Row({ label, children }) {
  return (
    <div className="grid grid-cols-[4.5rem_minmax(0,1fr)] gap-x-4 border-t py-3">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="flex max-w-[68ch] flex-col gap-2.5">{children}</dd>
    </div>
  )
}

/** What one agent did: what it read and checked, what it decided, and what happened next. */
function ActivityRecord({ activity, stepNumber }) {
  const { read = [], checked = [], decided, next } = activity
  const [nextStep, nextNote] = next ? describeNext(next, stepNumber) : ['Not recorded.', null]
  return (
    <dl className="text-sm">
      <Row label="Read">
        {read.length === 0 ? <p>Nothing.</p> : null}
        {read.map((item, index) => (
          <div key={index}>
            <p className="font-semibold">{item.label}</p>
            <LongText text={item.text} />
          </div>
        ))}
      </Row>
      <Row label="Checked">
        {checked.length === 0 ? <p>Nothing.</p> : null}
        {checked.map((item, index) => (
          <div key={index}>
            <p className="font-semibold">{item.label}</p>
            <p className="break-words">{item.result}</p>
          </div>
        ))}
      </Row>
      <Row label="Decided">
        <div>
          <p className="font-semibold">{decided?.result ?? 'Not recorded.'}</p>
          {decided?.reason ? <p className="break-words">{decided.reason}</p> : null}
        </div>
      </Row>
      <Row label="Next">
        <div>
          <p className="font-semibold">{nextStep}</p>
          {nextNote ? <p className="break-words">{nextNote}</p> : null}
        </div>
      </Row>
    </dl>
  )
}

function StageStructuredSummary({ agent, output }) {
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
            <Badge className={TONE_CLASSES.warning}>Multiple issues</Badge>
          ) : null}
        </div>
        {output.summary ? <p>{output.summary}</p> : null}
        {Array.isArray(output.hazard_indicators) && output.hazard_indicators.length > 0 ? (
          <p className="text-destructive">
            <span className="font-semibold">Hazard indicators:</span>{' '}
            {output.hazard_indicators.join(', ')}
          </p>
        ) : null}
        {Array.isArray(output.details) && output.details.length > 0 ? (
          <ul className="list-disc pl-5 text-muted-foreground">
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
            <Badge className={output.is_complete ? TONE_CLASSES.success : TONE_CLASSES.warning}>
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
          <p className="text-muted-foreground">{output.jurisdiction_message}</p>
        ) : null}
        {Array.isArray(output.missing_details) && output.missing_details.length > 0 ? (
          <p>
            <span className="font-semibold">Missing details:</span>{' '}
            {output.missing_details.join(', ')}
          </p>
        ) : null}
        {Array.isArray(output.possible_duplicate_ids) &&
        output.possible_duplicate_ids.length > 0 ? (
          <p>
            <span className="font-semibold">Possible duplicate IDs:</span>{' '}
            {output.possible_duplicate_ids.map((id) => `#${id}`).join(', ')}
          </p>
        ) : null}
        {output.citizen_question ? (
          <p>
            <span className="font-semibold">Citizen question:</span> {output.citizen_question}
          </p>
        ) : null}
      </div>
    )
  }

  if (agent === 'prioritization') {
    const entries = Object.entries(output.factor_ratings ?? output.factors ?? {})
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
          <ul className="grid gap-x-8 lg:grid-cols-2">
            {entries.map(([key, val]) => (
              <li key={key} className="border-t py-2">
                <div className="flex items-center justify-between gap-2 font-semibold">
                  <span>{formatCode(key)}</span>
                  {val?.rating ? <Badge variant="outline">{formatCode(val.rating)}</Badge> : null}
                </div>
                {val?.reason ? <p className="text-muted-foreground">{val.reason}</p> : null}
              </li>
            ))}
          </ul>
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
            <Badge className={TONE_CLASSES.warning}>No department matched</Badge>
          )}
          {confidence ? <Badge variant="outline">Confidence: {confidence}</Badge> : null}
          {Array.isArray(output.cited_chunk_ids) && output.cited_chunk_ids.length > 0 ? (
            <Badge variant="outline">{output.cited_chunk_ids.length} policy citation(s)</Badge>
          ) : null}
        </div>
        {output.reason ? <p>{output.reason}</p> : null}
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
        {output.summary ? <p>{output.summary}</p> : null}
        {Array.isArray(output.recommended_actions) && output.recommended_actions.length > 0 ? (
          <ul className="list-disc pl-5 text-muted-foreground">
            {output.recommended_actions.map((item, idx) => (
              <li key={idx}>{typeof item === 'string' ? item : item?.action}</li>
            ))}
          </ul>
        ) : null}
      </div>
    )
  }

  return null
}

/** The model's whole answer, with the facts about the call behind it. */
function FullAnswer({ stage }) {
  const [showJson, setShowJson] = useState(false)
  const facts = [
    ['Model', stage.model],
    ['Prompt', stage.prompt_version],
    ['Attempt', stage.attempt],
    ['Time taken', stage.duration_ms != null ? `${(stage.duration_ms / 1000).toFixed(1)} s` : null],
    ['Tokens in', stage.input_tokens],
    ['Tokens out', stage.output_tokens],
  ].filter(([, value]) => value != null)

  return (
    <div className="flex flex-col gap-3 border-t py-3 text-sm">
      {stage.error ? <p className="text-destructive">{stage.error}</p> : null}
      {stage.output ? <StageStructuredSummary agent={stage.agent} output={stage.output} /> : null}
      {facts.length > 0 ? (
        <dl className="flex flex-wrap gap-x-6 gap-y-1">
          {facts.map(([label, value]) => (
            <div key={label} className="flex gap-1.5">
              <dt className="text-muted-foreground">{label}</dt>
              <dd className="break-all">{value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {stage.output ? (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="self-start"
          aria-expanded={showJson}
          onClick={() => setShowJson(!showJson)}
        >
          {showJson ? 'Hide raw JSON' : 'Show raw JSON'}
        </Button>
      ) : null}
      {showJson ? (
        <pre className="max-h-96 overflow-auto rounded-md bg-muted p-3 text-xs">
          {JSON.stringify(stage.output, null, 2)}
        </pre>
      ) : null}
    </div>
  )
}

/** A section with a title that opens and closes it. */
function Disclosure({ label, agentName, open, onToggle, children }) {
  const id = useId()
  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        onClick={onToggle}
        className="inline-flex min-h-9 items-center gap-1.5 text-sm font-semibold text-primary hover:underline hover:underline-offset-4"
      >
        <ChevronDownIcon
          aria-hidden="true"
          className={cn('size-4 transition-transform', !open && '-rotate-90')}
        />
        <span>
          {label} <span className="sr-only">({agentName})</span>
        </span>
      </button>
      <div id={id} hidden={!open}>
        {children}
      </div>
    </div>
  )
}

function AgentStep({ meta, stage, isLast, defaultOpen, stepsOpen, onToggleSteps }) {
  const status = STATUSES[stage?.status] ?? STATUSES.pending
  const activity = stage?.activity
  const hasAnswer = Boolean(stage?.output || stage?.model || (stage?.error && !activity))
  const [answerChanged, setAnswerChanged] = useState(null) // null until the reader chooses
  const answerOpen = answerChanged ?? (defaultOpen && !activity)

  return (
    <li
      aria-current={stage?.status === 'running' ? 'step' : undefined}
      className="relative flex gap-4 pb-8 last:pb-0"
    >
      {!isLast ? (
        <span
          aria-hidden="true"
          className="absolute top-9 bottom-0 left-4 w-0.5 -translate-x-1/2 bg-border"
        />
      ) : null}
      <span
        aria-hidden="true"
        className={cn(
          'relative flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold',
          TONE_CLASSES[status.tone],
        )}
      >
        {meta.step_number}
      </span>

      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <h3 className="text-lg">{meta.shortTitle}</h3>
          <Badge className={TONE_CLASSES[status.tone]}>{status.label}</Badge>
          {stage?.created_at ? (
            <time dateTime={stage.created_at} className="ml-auto text-sm text-muted-foreground">
              {formatDateTime(stage.created_at)}
            </time>
          ) : null}
        </div>
        <p className="text-sm text-muted-foreground">{meta.description}</p>

        {status.note && !hasAnswer && !activity ? <p className="text-sm">{status.note}</p> : null}
        {activity && !stepsOpen && activity.decided ? (
          <p className="text-sm">
            <span className="font-semibold">Decided:</span> {activity.decided.result}
          </p>
        ) : null}

        {activity ? (
          <Disclosure
            label="What this agent did"
            agentName={meta.shortTitle}
            open={stepsOpen}
            onToggle={onToggleSteps}
          >
            <ActivityRecord activity={activity} stepNumber={meta.step_number} />
          </Disclosure>
        ) : null}
        {hasAnswer ? (
          <Disclosure
            label="Full answer"
            agentName={meta.shortTitle}
            open={answerOpen}
            onToggle={() => setAnswerChanged(!answerOpen)}
          >
            <FullAnswer stage={stage} />
          </Disclosure>
        ) : null}
      </div>
    </li>
  )
}

/**
 * The five agents in order, and what each one did for one complaint. `stages` comes from the
 * workflow trace. `defaultOpen` starts with every agent's steps showing.
 */
export function AgentPipelineStepper({ stages = [], defaultOpen = false, className }) {
  const [changed, setChanged] = useState({}) // which agents the reader opened or closed
  const isOpen = (agent) => changed[agent] ?? defaultOpen

  const byAgent = new Map(stages.map((stage) => [stage.agent, stage]))
  const finished = stages.filter((stage) => stage.status === 'completed').length
  const recorded = stages.filter((stage) => stage.activity)
  const unrecorded = stages.some((stage) => !stage.activity && (stage.output || stage.error))
  const allOpen = recorded.every((stage) => isOpen(stage.agent))

  return (
    <Card className={className}>
      <CardHeader>
        <div className="flex items-start justify-between gap-4">
          <div>
            <CardTitle>
              <h2>What each agent did</h2>
            </CardTitle>
            <CardDescription>
              {finished} of {PIPELINE_STAGES_META.length} agents finished. Phone numbers, emails and
              ID numbers are masked, as they were for the agents. Long texts are shortened.
            </CardDescription>
          </div>
          {recorded.length > 0 ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() =>
                setChanged(Object.fromEntries(recorded.map((stage) => [stage.agent, !allOpen])))
              }
            >
              {allOpen ? 'Hide all steps' : 'Show all steps'}
            </Button>
          ) : null}
        </div>
      </CardHeader>

      <CardContent className="gap-6">
        {unrecorded ? (
          <p className="rounded-md bg-muted px-4 py-3 text-sm">
            Agents that ran before steps were recorded show only their full answer. New complaints
            show every step.
          </p>
        ) : null}
        <ol aria-label="The five agents, in order">
          {PIPELINE_STAGES_META.map((meta, index) => (
            <AgentStep
              key={meta.agent}
              meta={meta}
              stage={byAgent.get(meta.agent)}
              isLast={index === PIPELINE_STAGES_META.length - 1}
              defaultOpen={defaultOpen}
              stepsOpen={isOpen(meta.agent)}
              onToggleSteps={() =>
                setChanged((previous) => ({ ...previous, [meta.agent]: !isOpen(meta.agent) }))
              }
            />
          ))}
        </ol>
      </CardContent>
    </Card>
  )
}
