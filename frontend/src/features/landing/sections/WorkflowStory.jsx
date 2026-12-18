import { useId, useRef, useState } from 'react'

import { Reveal } from '@/components/motion/Reveal'
import { useScrollProgress } from '@/components/motion/useScrollProgress'

import { WORKFLOW } from '../content'
import { ReviewIndicator } from '../parts/ReviewIndicator'
import { SectionHeading } from '../parts/SectionHeading'

// Arrow keys move along the path in either layout (a row on wide screens, a column on narrow).
const STEP_KEYS = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }

/**
 * The five agents as one connected path. The line between them fills as the section scrolls
 * through the screen, and each agent is a tab: choosing one shows what it does, what it produces
 * and the rule that keeps it in check. Keyboard: arrow keys, Home and End (WAI-ARIA tabs).
 */
export function WorkflowStory() {
  const { agents } = WORKFLOW
  const [active, setActive] = useState(0)
  const progressRef = useScrollProgress({ mode: 'through' })
  const tabRefs = useRef([])
  const baseId = useId()
  const tabId = (index) => `${baseId}-tab-${index}`
  const panelId = `${baseId}-panel`
  const agent = agents[active]

  function select(index) {
    setActive(index)
    tabRefs.current[index]?.focus()
  }

  function onKeyDown(event) {
    const last = agents.length - 1
    let next = null
    if (event.key in STEP_KEYS) {
      next = (active + STEP_KEYS[event.key] + agents.length) % agents.length
    } else if (event.key === 'Home') {
      next = 0
    } else if (event.key === 'End') {
      next = last
    }
    if (next === null) return
    event.preventDefault()
    select(next)
  }

  return (
    <section id="how" aria-labelledby="how-title" className="cf-dark cf-section cf-workflow">
      <div className="cf-container">
        <Reveal>
          <SectionHeading
            id="how-title"
            eyebrow={WORKFLOW.eyebrow}
            title={
              <>
                {WORKFLOW.title} <span className="cf-muted">{WORKFLOW.mutedTitle}</span>
              </>
            }
          >
            {WORKFLOW.lead}
          </SectionHeading>
        </Reveal>

        <div ref={progressRef} className="cf-path">
          <span className="cf-path__track" aria-hidden="true">
            <span className="cf-path__fill" />
          </span>
          <div role="tablist" aria-label="The five agents" className="cf-path__list">
            {agents.map((item, index) => (
              <button
                key={item.id}
                ref={(element) => {
                  tabRefs.current[index] = element
                }}
                type="button"
                role="tab"
                id={tabId(index)}
                aria-selected={index === active}
                aria-controls={panelId}
                tabIndex={index === active ? 0 : -1}
                data-state={index < active ? 'done' : index === active ? 'active' : 'next'}
                className="cf-path__node"
                onClick={() => setActive(index)}
                onKeyDown={onKeyDown}
              >
                <span className="cf-path__dot" aria-hidden="true">
                  {index + 1}
                </span>
                <span className="cf-path__text">
                  <span className="cf-path__name">{item.name}</span>
                  <span className="cf-path__summary">{item.summary}</span>
                </span>
              </button>
            ))}
          </div>
        </div>

        <div
          key={agent.id}
          role="tabpanel"
          id={panelId}
          aria-labelledby={tabId(active)}
          className="cf-agent cf-in-rise"
          style={{ '--cf-d': '480ms' }}
        >
          <div className="cf-agent__intro">
            <p className="cf-eyebrow">
              Step {active + 1} of {agents.length}
            </p>
            <h3 className="cf-h3">{agent.name}</h3>
            <p className="cf-lead">{agent.detail}</p>
          </div>
          <dl className="cf-agent__facts">
            <div>
              <dt>Produces</dt>
              <dd>{agent.output}</dd>
            </div>
            <div>
              <dt>Guardrail</dt>
              <dd>{agent.guardrail}</dd>
            </div>
          </dl>
        </div>

        <ReviewIndicator status="required" className="cf-workflow__review">
          {WORKFLOW.review}
        </ReviewIndicator>
      </div>
    </section>
  )
}
