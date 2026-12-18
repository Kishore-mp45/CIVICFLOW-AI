import { Link } from 'react-router-dom'

import { Reveal } from '@/components/motion/Reveal'
import { Button } from '@/components/ui/button'

import { CLOSING } from '../content'

/** The last call to action before the footer. */
export function ClosingCta() {
  return (
    <section aria-labelledby="closing-title" className="cf-section cf-closing">
      <Reveal className="cf-container cf-closing__inner">
        <h2 id="closing-title" className="cf-h2">
          {CLOSING.title}
        </h2>
        <p className="cf-lead">{CLOSING.lead}</p>
        <div className="cf-closing__actions">
          <Button asChild size="lg">
            <Link to="/register">Get started</Link>
          </Button>
          <Button asChild size="lg" variant="outline">
            <Link to="/login">I already have an account</Link>
          </Button>
        </div>
      </Reveal>
    </section>
  )
}
