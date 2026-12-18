import { CheckIcon } from 'lucide-react'

import { cn } from '@/lib/utils'

const STAGES = ['Received', 'Checked', 'With department', 'Being fixed', 'Fixed', 'Confirmed']

// Which stage each status has reached. Rejected, duplicate and withdrawn complaints leave the
// route, so no tracker is drawn for them; the status badge and messages explain what happened.
const STAGE_OF_STATUS = {
  SUBMITTED: 0,
  PROCESSING: 1,
  NEEDS_INFO: 1,
  UNDER_REVIEW: 1,
  ASSIGNED: 2,
  IN_PROGRESS: 3,
  RESOLVED: 4,
  CLOSED: 5,
}

/** The complaint's journey as stations on a line, derived only from its current status. */
export function StatusRoute({ status }) {
  const current = STAGE_OF_STATUS[status]
  if (current === undefined) return null

  return (
    <ol
      aria-label="Stages of your complaint"
      className="flex flex-col rounded-2xl bg-ink p-5 text-ink-foreground sm:flex-row"
    >
      {STAGES.map((stage, index) => {
        const done = index < current || status === 'CLOSED'
        const here = index === current
        return (
          <li
            key={stage}
            aria-current={here ? 'step' : undefined}
            className="group relative flex flex-1 items-center gap-3 pb-4 last:pb-0 sm:flex-col sm:gap-2 sm:pb-0 sm:text-center"
          >
            <span
              aria-hidden="true"
              className={cn(
                'absolute top-7 bottom-0 left-[0.8125rem] w-0.5 group-last:hidden',
                'sm:top-[0.8125rem] sm:right-[calc(-50%+1rem)] sm:bottom-auto sm:left-[calc(50%+1rem)] sm:h-0.5 sm:w-auto',
                index < current ? 'bg-signal' : 'bg-ink-foreground/15',
              )}
            />
            <span
              aria-hidden="true"
              className={cn(
                'flex size-7 shrink-0 items-center justify-center rounded-full border-2',
                done && 'border-signal bg-signal text-signal-foreground',
                !done && here && 'border-signal ring-4 ring-signal/25',
                !done && !here && 'border-ink-foreground/25',
              )}
            >
              {done ? <CheckIcon className="size-4" /> : null}
            </span>
            <span className={cn('text-sm', here ? 'font-semibold' : 'text-ink-muted')}>
              {stage}
              {done && !here ? <span className="sr-only"> (done)</span> : null}
            </span>
          </li>
        )
      })}
    </ol>
  )
}
