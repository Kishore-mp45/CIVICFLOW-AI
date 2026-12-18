import { Brand } from '@/components/layout/Brand'

import { CLOSING } from '../content'

export function LandingFooter() {
  return (
    <footer className="cf-footer">
      <div className="cf-container cf-footer__inner">
        <Brand className="text-foreground" />
        <p>{CLOSING.emergency}</p>
      </div>
    </footer>
  )
}
