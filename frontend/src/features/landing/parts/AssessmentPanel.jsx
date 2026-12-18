import { CheckIcon, CircleAlertIcon, ClockIcon } from 'lucide-react'

import { cn } from '@/lib/utils'

const STATES = {
  ok: { Icon: CheckIcon, text: 'Passed' },
  attention: { Icon: CircleAlertIcon, text: 'Needs attention' },
  pending: { Icon: ClockIcon, text: 'Pending' },
}

/**
 * A labelled list of checks, for example the AI verification panel.
 *
 * rows: [{ label, value, state: 'ok' | 'attention' | 'pending', meter?: 0..1 }]
 * `badge` sits beside the title (for example a ConceptBadge), `footer` holds the disclaimer.
 * With `animated`, rows rise in one after another and meters fill, using `--cf-s` delays, so
 * they play with a timeline when the panel is inside one.
 */
export function AssessmentPanel({
  title,
  rows,
  badge,
  footer,
  headingLevel: Heading = 'h3',
  animated = false,
  delay = 0,
  stagger = 300,
  className,
}) {
  return (
    <section className={cn('cf-panel', className)}>
      <div className="cf-panel__head">
        <Heading className="cf-panel__title">{title}</Heading>
        {badge}
      </div>
      <ul className="cf-panel__rows">
        {rows.map((row, index) => {
          const { Icon, text } = STATES[row.state] ?? STATES.pending
          const rowStart = delay + index * stagger
          return (
            <li
              key={row.label}
              data-state={row.state}
              className={cn('cf-row', animated && 'cf-in-rise')}
              style={animated ? { '--cf-s': `${rowStart}ms`, '--cf-d': '500ms' } : undefined}
            >
              <span className="cf-row__icon">
                <Icon aria-hidden="true" className="size-4" />
              </span>
              <span className="cf-row__label">
                {row.label}
                <span className="sr-only">: {text}</span>
              </span>
              <span className="cf-row__value">{row.value}</span>
              {typeof row.meter === 'number' ? (
                <span className="cf-row__meter" aria-hidden="true">
                  <span
                    className={animated ? 'cf-in-fill' : undefined}
                    style={{
                      '--cf-fill': row.meter,
                      ...(animated ? { '--cf-s': `${rowStart + 200}ms`, '--cf-d': '900ms' } : {}),
                    }}
                  />
                </span>
              ) : null}
            </li>
          )
        })}
      </ul>
      {footer ? <div className="cf-panel__foot">{footer}</div> : null}
    </section>
  )
}
