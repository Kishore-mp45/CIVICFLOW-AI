import { ArrowRightIcon } from 'lucide-react'
import { Fragment, useId } from 'react'
import { Link } from 'react-router-dom'

import { useInView } from '@/components/motion/useInView'
import { useTimeline } from '@/components/motion/useTimeline'
import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { DEMO_LINKS, DEMO_MARKERS, DEMO_STREETS, DEMO_VERIFICATION, HERO } from '../content'
import { CitySkyline, StreetFurniture } from '../illustrations/CityBackdrop'
import { MunicipalBuilding, MunicipalBuildingDefs } from '../illustrations/MunicipalBuilding'
import { StylizedMap } from '../illustrations/StylizedMap'
import { AssessmentPanel } from '../parts/AssessmentPanel'
import { ConceptBadge } from '../parts/ConceptBadge'
import { Eyebrow } from '../parts/Eyebrow'
import { useReplayOnView } from '../parts/useReplayOnView'
import { ReviewIndicator } from '../parts/ReviewIndicator'

/**
 * When each beat of the hero film starts, in milliseconds. The whole film is about 10.6 seconds.
 * Every element's base style is its finished state; these only time the way in.
 */
const T = {
  eyebrow: 200,
  headline: 400, // three lines, 150 ms apart
  lead: 1200,
  actions: 1500,
  frame: 1400,
  skyline: 1700,
  building: 1800, // sketched, then filled, over about 1.3 s
  furniture: 3000, // trees, lights, shelter, people, 200 ms apart
  streets: 4300,
  markers: 4800, // 230 ms apart
  links: 6700, // 500 ms apart
  panel: 8000,
  panelRows: 8400, // 380 ms apart
  closing: 9900,
}

const at = (ms, duration) => ({
  '--cf-s': `${ms}ms`,
  ...(duration ? { '--cf-d': `${duration}ms` } : {}),
})

/**
 * The landing hero: headline, call to action and a short illustrated "film" of how CivicFlow
 * turns a complaint into a verified resolution. The whole section is one timeline: it plays by
 * itself when the page opens, and again whenever the visitor scrolls back to it.
 */
export function HeroFilm() {
  const [rootRef, inView] = useInView({ threshold: 0.3, once: false })
  const timeline = useTimeline(rootRef)
  useReplayOnView(inView, timeline)
  const descriptionId = useId()

  return (
    <section ref={rootRef} aria-labelledby="hero-title" className="cf-hero">
      <div className="cf-container cf-hero__inner">
        <Eyebrow className="cf-in-fade" style={at(T.eyebrow)}>
          {HERO.eyebrow}
        </Eyebrow>

        <h1 id="hero-title" data-hero className="cf-display cf-h1 cf-hero__title">
          {/* The spaces sit between the lines, not inside them, so it reads as one sentence. */}
          {HERO.lines.map((line, i) => (
            <Fragment key={line.text}>
              {i > 0 ? ' ' : null}
              <span className="cf-line">
                <span
                  className={cn('cf-in-line-up', line.muted && 'cf-muted')}
                  style={at(T.headline + i * 150, 800)}
                >
                  {line.text}
                </span>
              </span>
            </Fragment>
          ))}
        </h1>

        <p className="cf-lead cf-hero__lead cf-in-rise" style={at(T.lead)}>
          {HERO.lead}
        </p>

        <div className="cf-hero__actions cf-in-rise" style={at(T.actions)}>
          <Button asChild size="lg">
            <Link to="/citizen/new">
              Report a problem
              <ArrowRightIcon aria-hidden="true" data-icon="inline-end" />
            </Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link to="/citizen">Track my complaint</Link>
          </Button>
        </div>

        <figure
          className="cf-film cf-in-fade"
          style={at(T.frame, 600)}
          aria-describedby={descriptionId}
        >
          <div className="cf-film__stage">
            <div className="cf-film__frame">
              <ConceptBadge className="cf-film__badge" />
              <svg
                viewBox="0 0 1200 750"
                role="img"
                aria-label={HERO.illustrationLabel}
                className="cf-film__svg"
              >
                <defs>
                  <MunicipalBuildingDefs />
                </defs>
                {/* Left of centre beside the AI panel; CSS re-centres it when the panel moves below. */}
                <g className="cf-film__upper">
                  <CitySkyline start={T.skyline} />
                  <g transform="translate(170 90.4) scale(0.92)">
                    <MunicipalBuilding start={T.building} />
                  </g>
                  <StreetFurniture start={T.furniture} />
                </g>
                <StylizedMap
                  streets={DEMO_STREETS}
                  markers={DEMO_MARKERS}
                  links={DEMO_LINKS}
                  streetsStart={T.streets}
                  markersStart={T.markers}
                  linksStart={T.links}
                />
              </svg>
            </div>

            <div className="cf-film__panel cf-in-rise" style={at(T.panel, 700)}>
              <AssessmentPanel
                className="cf-dark"
                title={DEMO_VERIFICATION.title}
                rows={DEMO_VERIFICATION.rows}
                animated
                delay={T.panelRows}
                stagger={380}
                footer={
                  <>
                    <ReviewIndicator status="required" />
                    <p className="mt-2">{DEMO_VERIFICATION.footer}</p>
                  </>
                }
              />
            </div>
          </div>

          <p className="cf-film__closing cf-in-rise" style={at(T.closing, 700)}>
            {HERO.closing}
          </p>

          <p id={descriptionId} className="sr-only">
            {HERO.description}
          </p>
        </figure>
      </div>
    </section>
  )
}
