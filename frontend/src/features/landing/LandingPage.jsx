import { SkipLink } from '@/components/layout/SkipLink'
import { usePageTitle } from '@/hooks/usePageTitle'

import './landing.css'
import { CityMapDemo } from './sections/CityMapDemo'
import { ClosingCta } from './sections/ClosingCta'
import { HeroFilm } from './sections/HeroFilm'
import { InputModes } from './sections/InputModes'
import { LandingFooter } from './sections/LandingFooter'
import { LandingHeader } from './sections/LandingHeader'
import { PrinciplesBand } from './sections/PrinciplesBand'
import { ProofOfFix } from './sections/ProofOfFix'
import { RecurrenceStory } from './sections/RecurrenceStory'
import { WorkflowStory } from './sections/WorkflowStory'

/**
 * The public landing page for signed-out visitors. Copy and demonstration data live in
 * `content.js`; each section is its own component in `sections/`.
 */
export default function LandingPage() {
  usePageTitle('Report it. Track it. Get it fixed.')

  return (
    <div className="cf-landing flex min-h-svh flex-col">
      <SkipLink />
      <LandingHeader />

      <main id="main-content" tabIndex={-1} className="flex flex-col outline-none">
        <HeroFilm />
        <InputModes />
        <div aria-hidden="true" className="cf-seam cf-seam--to-dark" />
        <WorkflowStory />
        <div aria-hidden="true" className="cf-seam cf-seam--to-light" />
        <ProofOfFix />
        <RecurrenceStory />
        <CityMapDemo />
        <PrinciplesBand />
        <ClosingCta />
      </main>

      <LandingFooter />
    </div>
  )
}
