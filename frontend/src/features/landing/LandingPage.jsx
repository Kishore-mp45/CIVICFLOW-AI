import {
  ArrowRightIcon,
  AudioLinesIcon,
  CameraIcon,
  CheckIcon,
  FileTextIcon,
  MessageSquareTextIcon,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { Brand } from '@/components/layout/Brand'
import { SkipLink } from '@/components/layout/SkipLink'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/usePageTitle'

const PHOTO_PAGE =
  'https://commons.wikimedia.org/wiki/File:Gyedong-gil_street_with_climbing_plants_at_golden_hour_in_Seoul_South_Korea.jpg'

const INPUTS = [
  { icon: MessageSquareTextIcon, title: 'Write it', text: 'A few lines are enough.' },
  { icon: CameraIcon, title: 'Photograph it', text: 'Show the pothole, the bin, the leak.' },
  { icon: AudioLinesIcon, title: 'Say it', text: 'Tamil, English, Hindi, Malayalam or Telugu.' },
  { icon: FileTextIcon, title: 'Attach it', text: 'PDF and Word letters are read too.' },
]

const STEPS = [
  { title: 'Report', text: 'Describe the problem and drop a pin on the map.' },
  { title: 'Check', text: 'The details, location and possible duplicates are verified.' },
  { title: 'Decide', text: 'Staff review the suggested priority and department.' },
  { title: 'Fix', text: 'A department officer carries out the work order.' },
  { title: 'Confirm', text: 'You see the result, rate it, or ask for it to be reopened.' },
]

const CAPABILITIES = [
  {
    title: 'Verification',
    text: 'Missing details are asked for, and reports of the same problem are linked.',
  },
  {
    title: 'Fair prioritisation',
    text: 'AI rates the impact factors. A fixed, published calculation gives the score.',
  },
  {
    title: 'Department routing',
    text: 'Only departments that exist can be chosen, with the policy passage cited.',
  },
  {
    title: 'People decide',
    text: 'Hazards, doubts and low confidence always go to a member of staff.',
  },
  {
    title: 'Mapped to your ward',
    text: 'Each report is placed in its area and shown on the municipal map.',
  },
  {
    title: 'Followed to the end',
    text: 'A timeline and notifications show every change of status.',
  },
]

// Facts about how the product is built, not claims about its results.
const FACTS = [
  { value: '5', label: 'specialist AI agents' },
  { value: '5', label: 'spoken languages' },
  { value: '4', label: 'roles with separate access' },
  { value: '100%', label: 'of status changes recorded' },
]

const SECTION = 'mx-auto w-full max-w-6xl px-4 sm:px-6'
const NAV_LINK =
  'hidden min-h-11 items-center rounded-full px-4 font-medium underline-offset-4 decoration-primary decoration-2 hover:underline md:flex'

/** A sample journey, drawn to explain the product. It is labelled as an example. */
function JourneyPreview() {
  const stops = [
    ['Received', 'Photo and voice note', true],
    ['Checked', 'No duplicate found', true],
    ['With Roads department', 'High priority', true],
    ['Being fixed', 'Crew on site', false],
  ]
  return (
    <figure>
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <span className="font-heading text-2xl font-semibold">Pothole near a bus stand</span>
        <span className="text-sm text-muted-foreground">Example</span>
      </figcaption>
      <ol className="mt-5 grid border-t border-input/60 sm:grid-cols-4">
        {stops.map(([title, detail, done]) => (
          <li key={title} className="flex gap-3 border-b py-4 pr-4 sm:flex-col sm:border-b-0">
            <span
              aria-hidden="true"
              className={`flex size-7 shrink-0 items-center justify-center rounded-full border-2 border-primary ${done ? 'bg-primary text-primary-foreground' : ''}`}
            >
              {done ? <CheckIcon className="size-4" /> : null}
            </span>
            <span>
              <span className="block font-semibold">{title}</span>
              <span className="text-sm text-muted-foreground">{detail}</span>
            </span>
          </li>
        ))}
      </ol>
    </figure>
  )
}

export default function LandingPage() {
  usePageTitle('Report it. Track it. Get it fixed.')

  return (
    <div className="flex min-h-svh flex-col">
      <SkipLink />
      <header className="border-b">
        <div className={`${SECTION} flex flex-wrap items-center justify-between gap-2 py-3`}>
          <Brand />
          <nav aria-label="Main" className="flex items-center gap-1 sm:gap-2">
            <a href="#how" className={NAV_LINK}>
              How it works
            </a>
            <a href="#capabilities" className={NAV_LINK}>
              Capabilities
            </a>
            <Button asChild variant="ghost">
              <Link to="/login">Sign in</Link>
            </Button>
            <Button asChild variant="outline">
              <Link to="/register">Create account</Link>
            </Button>
          </nav>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="flex flex-col outline-none">
        <section
          className={`${SECTION} grid items-center gap-10 py-10 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:gap-14 lg:py-14`}
        >
          <div className="min-w-0">
            <h1
              data-hero
              className="font-heading text-5xl leading-[1.02] font-semibold sm:text-7xl"
            >
              <span className="block">Report it. </span>
              <span className="block">Track it. </span>
              <span className="block text-primary">Get it fixed.</span>
            </h1>
            <p className="mt-6 max-w-md text-lg text-muted-foreground">
              CivicFlow AI turns a photo, a voice note or a few words about your street into a work
              order for the right department, and shows you every step until it is done.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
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
          </div>
          <img
            src="/images/street.jpg"
            alt="A quiet street lined with climbing plants and small shopfronts in evening light"
            width="1280"
            height="762"
            className="aspect-[4/3] w-full rounded-lg object-cover outline -outline-offset-1 outline-border lg:aspect-[5/4]"
          />
        </section>

        <section aria-label="Example complaint" className={`${SECTION} pb-16`}>
          <JourneyPreview />
        </section>

        <section aria-labelledby="inputs-title" className="bg-paper-2">
          <div
            className={`${SECTION} grid gap-8 py-20 lg:grid-cols-[minmax(0,4fr)_minmax(0,7fr)] lg:gap-14`}
          >
            <h2 id="inputs-title" className="text-4xl">
              Tell us in whatever way is easiest
            </h2>
            <ul className="border-t border-input/60">
              {INPUTS.map(({ icon: Icon, title, text }) => (
                <li
                  key={title}
                  className="grid grid-cols-[2rem_minmax(0,1fr)] items-baseline gap-x-4 border-b py-5 sm:grid-cols-[2rem_12rem_minmax(0,1fr)]"
                >
                  <Icon aria-hidden="true" className="size-6 self-center text-primary" />
                  <h3 className="text-2xl">{title}</h3>
                  <p className="col-start-2 text-muted-foreground sm:col-start-3">{text}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section id="how" aria-labelledby="how-title" className={`${SECTION} py-20`}>
          <h2 id="how-title" className="max-w-2xl text-4xl">
            From your street to a closed work order
          </h2>
          <ol className="mt-12 grid gap-8 md:grid-cols-5 md:gap-6">
            {STEPS.map((step, index) => (
              <li key={step.title} className="border-t border-input/60 pt-4">
                <span className="font-heading text-5xl font-semibold text-primary">
                  {index + 1}
                </span>
                <h3 className="mt-3 text-2xl">{step.title}</h3>
                <p className="mt-1 text-muted-foreground">{step.text}</p>
              </li>
            ))}
          </ol>
        </section>

        <section
          id="capabilities"
          aria-labelledby="capabilities-title"
          className="bg-ink text-ink-foreground"
        >
          <div
            className={`${SECTION} grid gap-10 py-20 lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] lg:gap-14`}
          >
            <div>
              <h2 id="capabilities-title" className="text-4xl sm:text-5xl">
                AI does the paperwork. People make the calls.
              </h2>
              <p className="mt-5 max-w-md text-lg text-ink-muted">
                Five agents read, check, rate, route and draft. Nothing they are unsure about is
                acted on without a person.
              </p>
              <dl className="mt-10 grid grid-cols-2 gap-x-6 gap-y-8">
                {FACTS.map((fact) => (
                  <div
                    key={fact.label}
                    className="flex flex-col-reverse justify-end border-t border-ink-foreground/20 pt-3"
                  >
                    <dt className="text-ink-muted">{fact.label}</dt>
                    <dd className="font-heading text-6xl font-semibold text-signal">
                      {fact.value}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
            <ul className="border-t border-ink-foreground/20">
              {CAPABILITIES.map(({ title, text }) => (
                <li key={title} className="border-b border-ink-foreground/20 py-5">
                  <h3 className="text-2xl">{title}</h3>
                  <p className="mt-1 text-ink-muted">{text}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <section className={`${SECTION} py-24`}>
          <h2 className="max-w-2xl text-4xl sm:text-5xl">Something broken on your street?</h2>
          <p className="mt-4 text-lg text-muted-foreground">
            Create a free citizen account and send your first report.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Button asChild size="lg">
              <Link to="/register">Get started</Link>
            </Button>
            <Button asChild size="lg" variant="outline">
              <Link to="/login">I already have an account</Link>
            </Button>
          </div>
        </section>
      </main>

      <footer className="border-t bg-paper-2">
        <div className={`${SECTION} flex flex-col gap-3 py-8 text-sm text-muted-foreground`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Brand className="text-foreground" />
            <p>Municipal complaints, handled in the open</p>
          </div>
          <p>In an emergency, contact the emergency services directly.</p>
          <p>
            Photograph:{' '}
            <a className="underline underline-offset-4" href={PHOTO_PAGE}>
              Basile Morin
            </a>{' '}
            (CC BY-SA 4.0, Wikimedia Commons), a street in Seoul
          </p>
        </div>
      </footer>
    </div>
  )
}
