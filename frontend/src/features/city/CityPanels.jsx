/* The detail panels that open over the city: a department, a landmark, or one grievance. */
import { ArrowUpRightIcon, CheckIcon, GitBranchIcon, PlayIcon, XIcon } from 'lucide-react'
import { Link } from 'react-router-dom'

import { ARCHETYPES } from '@/components/city/departments'
import { StatusBadge } from '@/components/common/StatusBadge'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'
import { formatDateTime } from '@/utils/format'
import { priorityLabel } from '@/utils/priority'

import { STAGES, stageOf } from './cityModel'

const PRIORITY_TONES = {
  low: 'bg-tone-neutral text-tone-neutral-foreground',
  medium: 'bg-tone-info text-tone-info-foreground',
  high: 'bg-tone-warning text-tone-warning-foreground',
  critical: 'bg-tone-danger text-tone-danger-foreground',
}

export function PriorityBadge({ level }) {
  if (!level) return null
  return <Badge className={PRIORITY_TONES[level] ?? ''}>{priorityLabel(level)}</Badge>
}

function PanelHeader({ eyebrow, title, accent, onClose, children }) {
  return (
    <div className="flex items-start gap-3 border-b border-border/70 p-5">
      <span
        aria-hidden="true"
        className="mt-1 size-3 shrink-0 rounded-full ring-4"
        style={{ background: accent, '--tw-ring-color': `${accent}33` }}
      />
      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">
          {eyebrow}
        </p>
        <h2 className="mt-0.5 text-xl leading-tight font-semibold">{title}</h2>
        {children}
      </div>
      <Button variant="ghost" size="icon" onClick={onClose} aria-label="Close details">
        <XIcon aria-hidden="true" />
      </Button>
    </div>
  )
}

function Figure({ value, label, tone }) {
  return (
    <div className="flex flex-col">
      <span className={cn('text-3xl font-semibold tabular-nums tracking-tight', tone)}>
        {value}
      </span>
      <span className="text-xs text-muted-foreground">{label}</span>
    </div>
  )
}

/** A stacked bar of incoming, in-progress and resolved work, with the numbers spelled out. */
function WorkloadBar({ stats, accent, share }) {
  const total = Math.max(1, stats.incoming + stats.inProgress + stats.resolved)
  const segments = [
    { key: 'incoming', value: stats.incoming, color: accent, label: 'Incoming' },
    { key: 'progress', value: stats.inProgress, color: '#0f9488', label: 'In progress' },
    { key: 'resolved', value: stats.resolved, color: '#22a35f', label: 'Resolved' },
  ]
  return (
    <div>
      <div className="flex items-baseline justify-between text-sm">
        <span className="font-medium">Workload</span>
        <span className="text-muted-foreground">
          {Math.round(share * 100)}% of the busiest department
        </span>
      </div>
      <div className="mt-2 flex h-2.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
        {segments.map((s) =>
          s.value ? (
            <span
              key={s.key}
              style={{ width: `${(s.value / total) * 100}%`, background: s.color }}
            />
          ) : null,
        )}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {segments.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="size-2 rounded-full"
              style={{ background: s.color }}
            />
            {s.label}: <span className="font-semibold text-foreground">{s.value}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

function GrievanceList({ items, onSelect, empty }) {
  if (!items.length) {
    return <p className="px-5 py-6 text-sm text-muted-foreground">{empty}</p>
  }
  return (
    <ul className="divide-y divide-border/70">
      {items.map((g) => (
        <li key={g.id}>
          <button
            type="button"
            onClick={() => onSelect(g)}
            className="flex w-full min-h-11 items-start gap-3 px-5 py-3 text-left transition-colors hover:bg-muted/60 focus-visible:bg-muted/60"
          >
            <span className="min-w-0 flex-1">
              <span className="flex flex-wrap items-center gap-2">
                <span className="font-semibold tabular-nums">{g.reference}</span>
                <StatusBadge status={g.status} />
              </span>
              <span className="mt-0.5 block truncate text-sm text-muted-foreground">
                {[g.category, g.priority ? priorityLabel(g.priority) : null]
                  .filter(Boolean)
                  .join(' · ') || 'Not categorised yet'}
              </span>
            </span>
            <ArrowUpRightIcon aria-hidden="true" className="mt-1 size-4 text-muted-foreground" />
          </button>
        </li>
      ))}
    </ul>
  )
}

const ACTIVE_FIRST = ['assigned', 'progress', 'review', 'processing', 'info', 'resolved', 'closed']

export function DepartmentPanel({ site, share, links, onClose, onSelectGrievance }) {
  const { stats } = site
  const items = [...stats.grievances].sort(
    (a, b) => ACTIVE_FIRST.indexOf(stageOf(a.status)) - ACTIVE_FIRST.indexOf(stageOf(b.status)),
  )
  return (
    <>
      <PanelHeader
        eyebrow={`Department · ${ARCHETYPES[site.archetype]?.label ?? 'Civic'}`}
        title={site.label}
        accent={site.accent}
        onClose={onClose}
      >
        {site.sample ? (
          <Badge className="mt-2 bg-tone-warning text-tone-warning-foreground">Sample data</Badge>
        ) : null}
      </PanelHeader>
      <div className="flex flex-col gap-5 border-b border-border/70 p-5">
        <div className="grid grid-cols-3 gap-3">
          <Figure value={stats.assigned} label="Assigned" />
          <Figure value={stats.pending} label="Pending" tone="text-primary" />
          <Figure value={stats.resolved} label="Resolved" tone="text-tone-success-foreground" />
        </div>
        <WorkloadBar stats={stats} accent={site.accent} share={share} />
        {links.workOrders ? (
          <Button asChild variant="outline" className="w-full">
            <Link to={links.workOrders}>
              Open work orders
              <ArrowUpRightIcon aria-hidden="true" data-icon="inline-end" />
            </Link>
          </Button>
        ) : null}
      </div>
      <h3 className="px-5 pt-4 pb-1 text-sm font-semibold">Assigned grievances</h3>
      <GrievanceList
        items={items}
        onSelect={onSelectGrievance}
        empty="No grievances are assigned to this department in your view."
      />
    </>
  )
}

const LANDMARK_STAGES = {
  hub: ['info'],
  ai: ['processing'],
  office: ['review'],
}

export function LandmarkPanel({ site, grievances, links, onClose, onSelectGrievance }) {
  const stages = LANDMARK_STAGES[site.id] ?? []
  const items = grievances.filter((g) => stages.includes(stageOf(g.status)))
  const waitingAtAi =
    site.id === 'ai'
      ? grievances.filter(
          (g) => g.departmentId == null && ['assigned', 'progress'].includes(stageOf(g.status)),
        )
      : []
  const all = [...items, ...waitingAtAi]
  return (
    <>
      <PanelHeader
        eyebrow="City landmark"
        title={site.label}
        accent={site.accent}
        onClose={onClose}
      >
        <p className="mt-2 text-sm text-muted-foreground">{site.description}</p>
      </PanelHeader>
      <div className="flex flex-col gap-4 border-b border-border/70 p-5">
        <Figure
          value={all.length}
          label={stages.map((s) => STAGES[s].label).join(', ') || 'Here now'}
        />
        {site.id === 'office' && links.reviews ? (
          <Button asChild className="w-full">
            <Link to={links.reviews}>
              Open the review queue
              <ArrowUpRightIcon aria-hidden="true" data-icon="inline-end" />
            </Link>
          </Button>
        ) : null}
        {site.id === 'ai' && links.pipeline ? (
          <Button asChild variant="outline" className="w-full">
            <Link to={links.pipeline}>
              <GitBranchIcon aria-hidden="true" data-icon="inline-start" />
              Open AI control
            </Link>
          </Button>
        ) : null}
      </div>
      <GrievanceList
        items={all}
        onSelect={onSelectGrievance}
        empty="Nothing is waiting here right now."
      />
    </>
  )
}

const JOURNEY = [
  { key: 'submitted', label: 'Submitted at the Citizen Hub' },
  { key: 'processing', label: 'Processed by the AI agents' },
  { key: 'review', label: 'Checked by Municipal Staff' },
  { key: 'assigned', label: 'Routed to the department' },
  { key: 'progress', label: 'Work in progress' },
  { key: 'resolved', label: 'Resolved' },
]

const JOURNEY_INDEX = {
  processing: 1,
  info: 1,
  review: 2,
  assigned: 3,
  progress: 4,
  resolved: 5,
  closed: 5,
}

export function GrievancePanel({
  grievance,
  departmentLabel,
  links,
  onClose,
  onReplay,
  canReplay,
}) {
  const stage = stageOf(grievance.status)
  const current = JOURNEY_INDEX[stage] ?? 0
  const closedOut = stage === 'closed'
  return (
    <>
      <PanelHeader
        eyebrow="Grievance"
        title={grievance.reference}
        accent="#1f6fe0"
        onClose={onClose}
      >
        <div className="mt-2 flex flex-wrap gap-2">
          <StatusBadge status={grievance.status} />
          <PriorityBadge level={grievance.priority} />
        </div>
      </PanelHeader>
      <div className="flex flex-col gap-5 p-5">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
          <div>
            <dt className="text-muted-foreground">Category</dt>
            <dd className="font-medium">{grievance.category ?? 'Not categorised yet'}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Department</dt>
            <dd className="font-medium">{departmentLabel ?? 'Not assigned yet'}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Submitted</dt>
            <dd className="font-medium">{formatDateTime(grievance.createdAt)}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Last change</dt>
            <dd className="font-medium">{formatDateTime(grievance.updatedAt)}</dd>
          </div>
        </dl>
        {grievance.description ? (
          <p className="line-clamp-4 text-sm text-foreground/90">{grievance.description}</p>
        ) : null}

        <div>
          <h3 className="text-sm font-semibold">Journey through the city</h3>
          <ol className="mt-3 flex flex-col">
            {JOURNEY.map((step, index) => {
              const done = !closedOut && index < current
              const here = !closedOut && index === current
              const last = index === JOURNEY.length - 1
              return (
                <li key={step.key} className="relative flex gap-3 pb-3 last:pb-0">
                  {!last ? (
                    <span
                      aria-hidden="true"
                      className={cn(
                        'absolute top-5 left-[9px] h-full w-0.5',
                        done ? 'bg-tone-success-foreground/60' : 'bg-border',
                      )}
                    />
                  ) : null}
                  <span
                    aria-hidden="true"
                    className={cn(
                      'relative flex size-5 shrink-0 items-center justify-center rounded-full border-2 bg-card',
                      done &&
                        'border-tone-success-foreground bg-tone-success-foreground text-white',
                      here && 'border-primary',
                      !done && !here && 'border-border',
                    )}
                  >
                    {done ? <CheckIcon className="size-3" strokeWidth={3} /> : null}
                    {here ? (
                      <span className="size-2 animate-pulse rounded-full bg-primary" />
                    ) : null}
                  </span>
                  <span
                    className={cn(
                      'text-sm',
                      here ? 'font-semibold' : done ? '' : 'text-muted-foreground',
                    )}
                  >
                    {step.label}
                    {here ? <span className="sr-only"> (current step)</span> : null}
                  </span>
                </li>
              )
            })}
          </ol>
          {closedOut ? (
            <p className="mt-2 text-sm text-muted-foreground">
              This grievance was closed out without a fix: <StatusBadge status={grievance.status} />
            </p>
          ) : null}
        </div>

        <div className="flex flex-col gap-2">
          {canReplay ? (
            <Button variant="outline" onClick={onReplay}>
              <PlayIcon aria-hidden="true" data-icon="inline-start" />
              Replay its journey
            </Button>
          ) : null}
          {links.workOrder ? (
            <Button asChild>
              <Link to={links.workOrder}>
                Open work order
                <ArrowUpRightIcon aria-hidden="true" data-icon="inline-end" />
              </Link>
            </Button>
          ) : null}
          {links.trace ? (
            <Button asChild variant="ghost">
              <Link to={links.trace}>
                <GitBranchIcon aria-hidden="true" data-icon="inline-start" />
                See how the AI handled it
              </Link>
            </Button>
          ) : null}
        </div>
      </div>
    </>
  )
}
