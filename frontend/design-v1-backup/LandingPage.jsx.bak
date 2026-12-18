import {
  ArrowRightIcon,
  AudioLinesIcon,
  BellRingIcon,
  CameraIcon,
  FileTextIcon,
  GaugeIcon,
  MapPinIcon,
  MessageSquareTextIcon,
  ShieldCheckIcon,
  SignpostIcon,
  UserCheckIcon,
} from 'lucide-react'
import { Link } from 'react-router-dom'

import { Brand } from '@/components/layout/Brand'
import { SkipLink } from '@/components/layout/SkipLink'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/usePageTitle'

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
    icon: ShieldCheckIcon,
    title: 'Verification',
    text: 'Missing details are asked for, and reports of the same problem are linked.',
  },
  {
    icon: GaugeIcon,
    title: 'Fair prioritisation',
    text: 'AI rates the impact factors. A fixed, published calculation gives the score.',
  },
  {
    icon: SignpostIcon,
    title: 'Department routing',
    text: 'Only departments that exist can be chosen, with the policy passage cited.',
  },
  {
    icon: UserCheckIcon,
    title: 'People decide',
    text: 'Hazards, doubts and low confidence always go to a member of staff.',
  },
  {
    icon: MapPinIcon,
    title: 'Mapped to your ward',
    text: 'Each report is placed in its area and shown on the municipal map.',
  },
  {
    icon: BellRingIcon,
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

/** A sample journey, drawn to explain the product. It is labelled as an example. */
function JourneyPreview() {
  const stops = [
    ['Received', 'Photo and voice note', true],
    ['Checked', 'No duplicate found', true],
    ['With Roads department', 'High priority', true],
    ['Being fixed', 'Crew on site', false],
  ]
  return (
    <figure className="rounded-3xl bg-card p-6 text-card-foreground shadow-lift sm:p-8">
      <figcaption className="flex items-center justify-between gap-3">
        <span className="font-heading text-lg font-semibold">Pothole near a bus stand</span>
        <span className="rounded-full bg-muted px-3 py-1 text-xs font-medium">Example</span>
      </figcaption>
      <ol className="mt-6 flex flex-col">
        {stops.map(([title, detail, done], index) => (
          <li key={title} className="relative flex gap-4 pb-6 last:pb-0">
            {index < stops.length - 1 ? (
              <span
                aria-hidden="true"
                className={`absolute top-5 left-[9px] h-full w-0.5 ${done ? 'bg-primary' : 'bg-border'}`}
              />
            ) : null}
            <span
              aria-hidden="true"
              className={`relative mt-0.5 size-5 shrink-0 rounded-full border-4 ${done ? 'border-primary bg-card' : 'animate-pulse border-signal bg-signal'}`}
            />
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
      <header className="bg-ink text-ink-foreground">
        <div className={`${SECTION} flex flex-wrap items-center justify-between gap-2 py-3`}>
          <Brand />
          <nav aria-label="Main" className="flex items-center gap-1 sm:gap-2">
            <a
              href="#how"
              className="hidden min-h-11 items-center rounded-lg px-3 text-ink-muted hover:text-ink-foreground md:flex"
            >
              How it works
            </a>
            <a
              href="#capabilities"
              className="hidden min-h-11 items-center rounded-lg px-3 text-ink-muted hover:text-ink-foreground md:flex"
            >
              Capabilities
            </a>
            <Button
              asChild
              variant="ghost"
              className="text-ink-foreground hover:bg-white/10 hover:text-ink-foreground"
            >
              <Link to="/login">Sign in</Link>
            </Button>
            <Button asChild className="bg-signal text-signal-foreground hover:bg-signal/90">
              <Link to="/register">Create account</Link>
            </Button>
          </nav>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="flex flex-col outline-none">
        <section className="street-grid bg-ink text-ink-foreground">
          <div
            className={`${SECTION} grid items-center gap-12 py-14 lg:grid-cols-[7fr_5fr] lg:py-24`}
          >
            <div>
              <p className="inline-flex items-center gap-2 rounded-full border border-white/20 px-3 py-1 text-sm text-ink-muted">
                <span aria-hidden="true" className="size-2 rounded-full bg-signal" />
                Municipal complaints, handled in the open
              </p>
              <h1
                data-hero
                className="mt-5 font-heading text-5xl leading-[1.05] font-bold text-balance sm:text-6xl"
              >
                <span className="block">Report it. </span>
                <span className="block">Track it. </span>
                <span className="block text-signal">Get it fixed.</span>
              </h1>
              <p className="mt-5 max-w-xl text-lg text-ink-muted">
                CivicFlow AI turns a photo, a voice note or a few words about your street into a
                work order for the right department, and shows you every step until it is done.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Button
                  asChild
                  size="lg"
                  className="bg-signal text-signal-foreground hover:bg-signal/90"
                >
                  <Link to="/citizen/new">
                    Report a problem
                    <ArrowRightIcon aria-hidden="true" data-icon="inline-end" />
                  </Link>
                </Button>
                <Button
                  asChild
                  size="lg"
                  variant="outline"
                  className="border-white/30 bg-transparent text-ink-foreground hover:border-white/60 hover:bg-white/10 hover:text-ink-foreground"
                >
                  <Link to="/citizen">Track my complaint</Link>
                </Button>
              </div>
            </div>
            <JourneyPreview />
          </div>
        </section>

        <section aria-labelledby="inputs-title" className={`${SECTION} py-16`}>
          <h2 id="inputs-title" className="text-3xl">
            Tell us in whatever way is easiest
          </h2>
          <ul className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {INPUTS.map(({ icon: Icon, title, text }) => (
              <li key={title} className="rounded-2xl border bg-card p-5 shadow-card">
                <Icon aria-hidden="true" className="size-7 text-primary" />
                <h3 className="mt-4 text-lg">{title}</h3>
                <p className="mt-1 text-sm text-muted-foreground">{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section id="how" aria-labelledby="how-title" className="border-y bg-card">
          <div className={`${SECTION} py-16`}>
            <h2 id="how-title" className="text-3xl">
              From your street to a closed work order
            </h2>
            <ol className="mt-10 grid gap-8 md:grid-cols-5 md:gap-4">
              {STEPS.map((step, index) => (
                <li key={step.title} className="relative">
                  {index < STEPS.length - 1 ? (
                    <span
                      aria-hidden="true"
                      className="absolute top-5 left-10 hidden h-0.5 w-full bg-primary/30 md:block"
                    />
                  ) : null}
                  <span className="relative flex size-10 items-center justify-center rounded-full bg-primary font-heading font-semibold text-primary-foreground">
                    {index + 1}
                  </span>
                  <h3 className="mt-4 text-lg">{step.title}</h3>
                  <p className="mt-1 text-sm text-muted-foreground">{step.text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section
          id="capabilities"
          aria-labelledby="capabilities-title"
          className={`${SECTION} py-16`}
        >
          <h2 id="capabilities-title" className="text-3xl">
            AI does the paperwork. People make the calls.
          </h2>
          <p className="mt-3 max-w-2xl text-muted-foreground">
            Five agents read, check, rate, route and draft. Nothing they are unsure about is acted
            on without a person.
          </p>
          <ul className="mt-8 grid gap-x-8 gap-y-10 sm:grid-cols-2 lg:grid-cols-3">
            {CAPABILITIES.map(({ icon: Icon, title, text }) => (
              <li key={title} className="border-t-2 border-foreground/80 pt-4">
                <Icon aria-hidden="true" className="size-6 text-primary" />
                <h3 className="mt-3 text-xl">{title}</h3>
                <p className="mt-1 text-muted-foreground">{text}</p>
              </li>
            ))}
          </ul>
        </section>

        <section aria-label="By design" className="bg-ink text-ink-foreground">
          <dl className={`${SECTION} grid grid-cols-2 gap-8 py-12 lg:grid-cols-4`}>
            {FACTS.map((fact) => (
              <div key={fact.label} className="flex flex-col-reverse">
                <dt className="text-ink-muted">{fact.label}</dt>
                <dd className="font-heading text-5xl font-bold text-signal">{fact.value}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section className={`${SECTION} py-20 text-center`}>
          <h2 className="text-4xl">Something broken on your street?</h2>
          <p className="mt-3 text-muted-foreground">
            Create a free citizen account and send your first report.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <Button asChild size="lg">
              <Link to="/register">Get started</Link>
            </Button>
            <Button asChild size="lg" variant="outline">
              <Link to="/login">I already have an account</Link>
            </Button>
          </div>
        </section>
      </main>

      <footer className="border-t bg-card">
        <div
          className={`${SECTION} flex flex-wrap items-center justify-between gap-3 py-6 text-sm text-muted-foreground`}
        >
          <Brand className="text-foreground" />
          <p>In an emergency, contact the emergency services directly.</p>
        </div>
      </footer>
    </div>
  )
}
