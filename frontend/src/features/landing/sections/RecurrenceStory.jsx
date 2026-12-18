import { CircleAlertIcon } from 'lucide-react'
import { useEffect, useId, useRef } from 'react'

import { Reveal } from '@/components/motion/Reveal'
import { useInView } from '@/components/motion/useInView'
import { useTimeline } from '@/components/motion/useTimeline'

import { RECURRENCE } from '../content'
import { CategoryGlyph } from '../illustrations/CategoryGlyph'
import { AssessmentPanel } from '../parts/AssessmentPanel'
import { ConceptBadge } from '../parts/ConceptBadge'
import { FilmControls } from '../parts/FilmControls'
import { SectionHeading } from '../parts/SectionHeading'

/** When each beat starts, in milliseconds. The film is about seven seconds. */
const T = {
  streets: 0,
  first: 600, // the pothole is reported
  firstEvent: 700,
  lineOne: 1100,
  fixed: 2000, // marked as repaired
  fixedEvent: 2100,
  lineTwo: 2600,
  radius: 3700, // the distance that counts as "the same place"
  again: 3900, // reported again
  againEvent: 4000,
  alert: 5000,
  alertRows: 5300, // 280 ms apart
}

const at = (ms, duration) => ({
  '--cf-s': `${ms}ms`,
  ...(duration ? { '--cf-d': `${duration}ms` } : {}),
})

const EVENT_STARTS = [T.firstEvent, T.fixedEvent, T.againEvent]
// Each line runs down from an event to the next one, so the last event has none.
const LINE_STARTS = [T.lineOne, T.lineTwo, null]
const LINE_LENGTHS = [900, 1300, null]

// The street where it happens. The scene is drawn on a 640 x 420 grid; VIEW crops in around the
// spot (same proportions as the frame) so the markers read clearly.
const VIEW = '120 90 400 262.5'

// Building footprints either side of the main road: [x, y, width, height].
const BLOCKS = [
  [172, 134, 60, 48],
  [244, 140, 70, 42],
  [396, 132, 60, 54],
  [470, 136, 40, 44],
  [176, 238, 54, 62],
  [250, 262, 44, 38],
  [372, 240, 74, 56],
  [460, 244, 46, 52],
]
const SPOT = { x: 300, y: 212 }

function RecurrenceScene() {
  return (
    <g aria-hidden="true">
      <path
        d="M0 120 C200 110 440 130 640 118 M0 318 C220 328 420 308 640 322 M150 0 C160 140 140 280 156 420 M470 0 C460 160 485 300 472 420"
        pathLength="1"
        className="cf-streets cf-in-draw"
        style={at(T.streets, 1200)}
      />
      <path
        d="M0 214 C210 202 430 226 640 210"
        className="cf-main-road cf-in-fade"
        style={at(T.streets, 900)}
      />
      <path
        d="M0 214 C210 202 430 226 640 210"
        className="cf-main-road__line cf-in-fade"
        style={at(T.streets + 300, 900)}
      />
      <g className="cf-in-fade" style={at(T.streets + 200, 900)}>
        {BLOCKS.map(([x, y, width, height]) => (
          <rect
            key={`${x}-${y}`}
            x={x}
            y={y}
            width={width}
            height={height}
            rx="3"
            className="cf-block"
          />
        ))}
      </g>
      {/* The bus stop the citizen mentions */}
      <g transform="translate(372 176)" className="cf-in-fade" style={at(T.streets + 400)}>
        <rect x="-14" y="-9" width="28" height="18" rx="3" className="cf-bus-stop" />
        <path d="M-8 -2 h16 M-8 3 h16" className="cf-bus-stop__lines" />
      </g>

      {/* First report */}
      <g transform={`translate(${SPOT.x} ${SPOT.y})`}>
        <g className="cf-in-pop" style={at(T.first)}>
          <CategoryGlyph category="pothole" />
        </g>
        {/* Repaired */}
        <g transform="translate(15 -15)">
          <g className="cf-in-pop" style={at(T.fixed)}>
            <circle r="10" className="cf-fixed-badge" />
            <path d="M-4.5 0 l3 3 l6 -6.5" className="cf-fixed-badge__tick" />
          </g>
        </g>
        {/* The distance that counts as the same place */}
        <circle r="58" className="cf-radius cf-in-scale" style={at(T.radius, 700)} />
        {/* Reported again */}
        <g transform="translate(20 22)">
          <g className="cf-in-pop" style={at(T.again)}>
            <circle
              r="15"
              className="cf-marker-ring cf-marker-ring--alert cf-ambient-ring"
              data-cf-ambient
            />
            <CategoryGlyph category="pothole" />
          </g>
        </g>
      </g>
    </g>
  )
}

/**
 * Recurrence detection, told as a short film: a pothole is reported, repaired, and reported again
 * at the same place, and CivicFlow flags it. It waits until it is on screen to start, and has its
 * own controls, named so they are not confused with the hero's.
 */
export function RecurrenceStory() {
  const [rootRef, inView] = useInView({ threshold: 0.35 })
  const timeline = useTimeline(rootRef, { autoplay: false })
  const started = useRef(false)
  const descriptionId = useId()
  const { status, reduced, play } = timeline

  useEffect(() => {
    // Start once, the first time it is on screen. The timeline settles on 'paused' at the first
    // frame once it has attached; before that the status is stale, so wait for it. Reduced
    // motion rests on the last frame and an old browser shows it as it is: neither is started.
    // If the visitor has already played it, their choice stands.
    if (status === 'playing' || status === 'ended') started.current = true
    if (!inView || started.current || reduced || status !== 'paused') return
    started.current = true
    play()
  }, [inView, status, reduced, play])

  return (
    <section
      ref={rootRef}
      aria-labelledby="recurrence-title"
      className="cf-section cf-section--alt"
    >
      <div className="cf-container">
        <Reveal>
          <SectionHeading
            id="recurrence-title"
            eyebrow={RECURRENCE.eyebrow}
            title={
              <>
                {RECURRENCE.title} <span className="cf-muted">{RECURRENCE.mutedTitle}</span>{' '}
                {RECURRENCE.titleEnd}
              </>
            }
          >
            {RECURRENCE.lead}
          </SectionHeading>
        </Reveal>

        <figure className="cf-recurrence" aria-describedby={descriptionId}>
          <div className="cf-recurrence__frame">
            <ConceptBadge className="cf-recurrence__badge" />
            <svg viewBox={VIEW} role="img" aria-label={RECURRENCE.illustrationLabel}>
              <RecurrenceScene />
            </svg>
          </div>

          <div className="cf-recurrence__side">
            <ol className="cf-rtimeline" aria-label="Timeline, illustrative days">
              {RECURRENCE.events.map((event, index) => (
                <li
                  key={event.id}
                  className="cf-rtimeline__item cf-in-rise"
                  data-event={event.id}
                  style={at(EVENT_STARTS[index], 520)}
                >
                  {LINE_STARTS[index] !== null ? (
                    <span
                      className="cf-rtimeline__line cf-in-fill-y"
                      aria-hidden="true"
                      style={at(LINE_STARTS[index], LINE_LENGTHS[index])}
                    />
                  ) : null}
                  <span className="cf-rtimeline__dot" aria-hidden="true" />
                  <span className="cf-rtimeline__day">{event.day}</span>
                  <span className="cf-rtimeline__title">{event.title}</span>
                  <span className="cf-rtimeline__note">{event.note}</span>
                </li>
              ))}
            </ol>

            <div className="cf-in-rise" style={at(T.alert, 600)}>
              <AssessmentPanel
                className="cf-dark"
                title={
                  <span className="cf-alert-title">
                    <CircleAlertIcon aria-hidden="true" className="size-4" />
                    {RECURRENCE.alert.title}
                  </span>
                }
                rows={RECURRENCE.alert.rows}
                animated
                delay={T.alertRows}
                stagger={280}
                footer={RECURRENCE.alert.footer}
              />
            </div>
          </div>

          <FilmControls
            timeline={timeline}
            name="recurrence animation"
            className="cf-recurrence__controls"
          />
          <p id={descriptionId} className="sr-only">
            {RECURRENCE.description}
          </p>
        </figure>
      </div>
    </section>
  )
}
