import { InfoIcon, ShieldAlertIcon } from 'lucide-react'
import { useState } from 'react'

import { Reveal } from '@/components/motion/Reveal'
import { canObserve, useInView } from '@/components/motion/useInView'
import { useReducedMotion } from '@/components/motion/useReducedMotion'

import { PROOF_OF_FIX } from '../content'
import { RoadScene } from '../illustrations/RoadBeforeAfter'
import { AssessmentPanel } from '../parts/AssessmentPanel'
import { ConceptBadge } from '../parts/ConceptBadge'
import { PlayInView } from '../parts/PlayInView'
import { ReviewIndicator } from '../parts/ReviewIndicator'
import { SectionHeading } from '../parts/SectionHeading'

/**
 * Before and after, one laid over the other. The visitor drags (or uses the arrow keys) to move
 * the divide. The first time it scrolls into view it sweeps from "before" to an even split, as a
 * hint that it can be moved; after that it only follows the visitor.
 */
function BeforeAfter() {
  const reduced = useReducedMotion()
  const [ref, inView] = useInView({ threshold: 0.45 })
  const [chosen, setChosen] = useState(null)
  const held = !reduced && canObserve() && !inView
  // Percentage of the width that shows the "before" picture, from the left.
  const split = chosen ?? (held ? 100 : 50)

  return (
    <figure
      ref={ref}
      className="cf-compare"
      data-cf-auto={chosen === null ? 'true' : 'false'}
      style={{ '--cf-split': `${split}%` }}
    >
      <div className="cf-compare__frame">
        <svg viewBox="0 0 800 500" role="img" aria-label={PROOF_OF_FIX.illustrationLabel}>
          <RoadScene state="before" />
        </svg>
        <svg viewBox="0 0 800 500" aria-hidden="true" className="cf-compare__after">
          <RoadScene state="after" />
        </svg>
        <span className="cf-compare__handle" aria-hidden="true" />
        <span className="cf-compare__tag cf-compare__tag--before" aria-hidden="true">
          {PROOF_OF_FIX.before}
        </span>
        <span className="cf-compare__tag cf-compare__tag--after" aria-hidden="true">
          {PROOF_OF_FIX.after}
        </span>
        <ConceptBadge className="cf-compare__badge" />
        <input
          type="range"
          min={0}
          max={100}
          step={1}
          value={split}
          className="cf-compare__range"
          aria-label={PROOF_OF_FIX.comparisonLabel}
          aria-valuetext={`${split}% before, ${100 - split}% after repair`}
          onChange={(event) => setChosen(Number(event.currentTarget.value))}
        />
      </div>
      <figcaption className="cf-compare__caption">
        Drag across the picture, or use the arrow keys, to compare.
      </figcaption>
    </figure>
  )
}

/** Proof of fix: before and after, an AI assessment of the repair, and a person who decides. */
export function ProofOfFix() {
  const { panel } = PROOF_OF_FIX
  return (
    <section aria-labelledby="proof-title" className="cf-section cf-proof">
      <div className="cf-container">
        <Reveal>
          <SectionHeading
            id="proof-title"
            eyebrow={PROOF_OF_FIX.eyebrow}
            title={PROOF_OF_FIX.title}
          >
            {PROOF_OF_FIX.lead}
          </SectionHeading>
        </Reveal>

        <div className="cf-proof__grid">
          <BeforeAfter />

          <PlayInView className="cf-proof__side">
            <AssessmentPanel
              className="cf-dark cf-in-rise"
              title={panel.title}
              rows={panel.rows}
              badge={<ConceptBadge />}
              animated
              delay={300}
              stagger={260}
              footer={
                <>
                  <p className="cf-proof__disclaimer">
                    <ShieldAlertIcon aria-hidden="true" className="size-4" />
                    {panel.disclaimer}
                  </p>
                  <ReviewIndicator status="pending" />
                  <p className="mt-2">{panel.footer}</p>
                </>
              }
            />
            <p className="cf-proof__today">
              <InfoIcon aria-hidden="true" className="size-4" />
              <span>{PROOF_OF_FIX.today}</span>
            </p>
          </PlayInView>
        </div>
      </div>
    </section>
  )
}
