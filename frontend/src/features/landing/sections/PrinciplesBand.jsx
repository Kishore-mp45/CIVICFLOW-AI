import {
  BellRingIcon,
  GaugeIcon,
  MapPinIcon,
  ShieldCheckIcon,
  SignpostIcon,
  UserCheckIcon,
} from 'lucide-react'

import { Reveal } from '@/components/motion/Reveal'
import { useCountUp } from '@/components/motion/useCountUp'

import { PRINCIPLES } from '../content'
import { SectionHeading } from '../parts/SectionHeading'

const ICONS = {
  verify: ShieldCheckIcon,
  priority: GaugeIcon,
  route: SignpostIcon,
  people: UserCheckIcon,
  map: MapPinIcon,
  notify: BellRingIcon,
}

/**
 * One design fact. The number counts up once on screen; screen readers get the final value.
 * The final number, invisible, reserves its width, so the suffix never moves while counting.
 */
function Fact({ value, suffix = '', label }) {
  const [ref, shown] = useCountUp(value)
  return (
    <div className="cf-fact">
      <dt className="cf-fact__label">{label}</dt>
      <dd className="cf-fact__value">
        <span ref={ref} aria-hidden="true">
          <span className="cf-fact__digits">
            <span className="cf-fact__reserve">{value}</span>
            <span>{Math.round(shown)}</span>
          </span>
          {suffix}
        </span>
        <span className="sr-only">
          {value}
          {suffix}
        </span>
      </dd>
    </div>
  )
}

/** The principles CivicFlow is built on, and the facts that follow from its design. */
export function PrinciplesBand() {
  return (
    <section id="capabilities" aria-labelledby="capabilities-title" className="cf-principles">
      <div className="cf-section cf-section--alt">
        <div className="cf-container">
          <Reveal>
            <SectionHeading
              id="capabilities-title"
              eyebrow={PRINCIPLES.eyebrow}
              title={
                <>
                  {PRINCIPLES.title} <span className="cf-muted">{PRINCIPLES.mutedTitle}</span>
                </>
              }
            >
              {PRINCIPLES.lead}
            </SectionHeading>
          </Reveal>
          <ul className="cf-principles__list">
            {PRINCIPLES.items.map((item, index) => {
              const Icon = ICONS[item.icon]
              return (
                <Reveal as="li" key={item.title} delay={(index % 3) * 80} className="cf-principle">
                  <Icon aria-hidden="true" className="size-5" />
                  <h3 className="cf-h3">{item.title}</h3>
                  <p>{item.text}</p>
                </Reveal>
              )
            })}
          </ul>
        </div>
      </div>

      <div className="cf-dark">
        <dl className="cf-container cf-facts" aria-label="By design">
          {PRINCIPLES.facts.map((fact) => (
            <Fact key={fact.label} {...fact} />
          ))}
        </dl>
      </div>
    </section>
  )
}
