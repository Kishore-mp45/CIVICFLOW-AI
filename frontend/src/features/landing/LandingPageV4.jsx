/*
 * The public landing page, design v4 ("The Civic Gazette").
 * Same content and features as LandingPage.jsx (design v3), which is kept as it was:
 * the animated demo city, the agent network, the journey steps and every link.
 * The hero city is an illustration (features/city/useDemoCity.js), not municipal data.
 */
import { motion, useMotionValue, useReducedMotion, useSpring } from 'framer-motion'
import {
  ArrowRightIcon,
  AudioLinesIcon,
  Building2Icon,
  CameraIcon,
  FileTextIcon,
  MessageSquareTextIcon,
  RouteIcon,
  SparklesIcon,
} from 'lucide-react'
import { useEffect } from 'react'
import { Link } from 'react-router-dom'

import { AgentNetwork } from '@/components/agents/AgentNetwork'
import { CityScene } from '@/components/city/CityScene'
import { SkipLink } from '@/components/layout/SkipLink'
import { DEMO_STEPS, useDemoCity } from '@/features/city/useDemoCity'
import { usePageTitle } from '@/hooks/usePageTitle'
import { cn } from '@/lib/utils'

import './landing-v4.css'

const SECTION = 'mx-auto w-full max-w-7xl px-5 sm:px-8'

const STORY = [
  {
    icon: Building2Icon,
    title: 'Buildings are departments',
    text: 'Water, roads, lighting, sanitation: each department has its own building, with its live workload on the door.',
  },
  {
    icon: SparklesIcon,
    title: 'Markers are grievances',
    text: 'Every report becomes a glowing marker. You can follow it from the Citizen Hub to the team fixing it.',
  },
  {
    icon: RouteIcon,
    title: 'Roads tell the story',
    text: 'Blue routes are grievances on the move. When the work is done, the route turns green.',
  },
]

const VOICES = [
  { icon: MessageSquareTextIcon, title: 'Write it', text: 'A few lines are enough.' },
  { icon: CameraIcon, title: 'Photograph it', text: 'Show the pothole, the bin, the leak.' },
  { icon: AudioLinesIcon, title: 'Say it', text: 'Tamil, English, Hindi, Malayalam or Telugu.' },
  { icon: FileTextIcon, title: 'Attach it', text: 'Letters in PDF and Word are read too.' },
]

const ROLES = [
  { title: 'Citizens', text: 'Report a problem and follow it to the fix.' },
  { title: 'Municipal Staff', text: 'Review what the AI suggests, then approve or correct it.' },
  { title: 'Department Officers', text: 'Receive clear work orders and close them with proof.' },
  { title: 'Admins', text: 'Manage departments, policies, people and the audit trail.' },
]

/** The whole-city camera for the framed plate: [x, y, width, height] in city units. */
const PLATE_BOX = [-330, -215, 740, 740]

function Mark({ className }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn('size-9 shrink-0', className)}>
      <rect width="32" height="32" fill="#1f3d33" />
      <path
        d="M9 23c0-7 14-7 14-14"
        fill="none"
        stroke="#f3ecdf"
        strokeWidth="2.5"
        strokeLinecap="square"
      />
      <circle cx="9" cy="23" r="3.5" fill="#f3ecdf" />
      <circle cx="23" cy="9" r="3.5" fill="#e9774f" />
    </svg>
  )
}

function Wordmark({ className }) {
  return (
    <Link
      to="/"
      className={cn('flex min-h-11 items-center gap-2.5 whitespace-nowrap', className)}
      aria-label="CivicFlow AI, home"
    >
      <Mark />
      <span translate="no" className="font-[family-name:var(--serif)] text-xl tracking-tight">
        CivicFlow <em className="text-[var(--vermilion)]">AI</em>
      </span>
    </Link>
  )
}

/** Section heading: a tracked-caps number and label above a serif headline. */
function Heading({ no, label, children, className, tone }) {
  return (
    <div className={className}>
      <p
        className={cn(
          'kicker flex flex-wrap items-center gap-x-3 gap-y-1',
          tone === 'light' ? 'text-[#f0b79f]' : 'text-[var(--vermilion)]',
        )}
      >
        <span>§ {no}</span>
        <span aria-hidden="true" className="h-px w-10 bg-current opacity-60" />
        <span>{label}</span>
      </p>
      <h2 className="mt-4 text-[clamp(2rem,1.3rem+2.8vw,3.6rem)] leading-[1.05]">{children}</h2>
    </div>
  )
}

/** The framed city. It leans gently towards the pointer. */
function CityPlate({ demo }) {
  const reduce = useReducedMotion()
  const px = useMotionValue(0)
  const py = useMotionValue(0)
  const sx = useSpring(px, { stiffness: 50, damping: 18 })
  const sy = useSpring(py, { stiffness: 50, damping: 18 })

  useEffect(() => {
    if (reduce) return undefined
    const onMove = (event) => {
      px.set((event.clientX / window.innerWidth - 0.5) * -18)
      py.set((event.clientY / window.innerHeight - 0.5) * -12)
    }
    window.addEventListener('pointermove', onMove)
    return () => window.removeEventListener('pointermove', onMove)
  }, [reduce, px, py])

  return (
    <figure className="relative">
      <div className="plate aspect-[5/4] overflow-hidden sm:aspect-[4/3] lg:aspect-[1/1] xl:aspect-[10/9]">
        <p className="sr-only">
          Illustration: a miniature city on a lake where grievances travel as glowing markers from
          the Citizen Hub, through the AI operations centre, to department buildings.
        </p>
        <motion.div
          aria-hidden="true"
          style={reduce ? undefined : { x: sx, y: sy }}
          className="absolute -inset-5"
        >
          <CityScene
            className="h-full"
            fit="cover"
            baseBox={PLATE_BOX}
            sites={demo.sites}
            routes={demo.routes}
            markers={demo.markers}
            bubbles={demo.bubbles}
            focusRouteIds={demo.focusRouteIds}
          />
        </motion.div>
      </div>

      <Slip className="-top-4 left-3 sm:-left-6" dot="#1f6fe0" delay={2.2}>
        <b>New grievance</b>
        <span>Pothole on Market Road</span>
      </Slip>
      <Slip className="top-[22%] -right-3 sm:-right-6" dot="#0f9488" delay={2.8}>
        <b>Routed by AI in 2.4s</b>
        <span>Roads and Potholes</span>
      </Slip>
      <Slip className="bottom-[12%] -left-3 sm:-left-8" dot="#1f9d57" delay={3.4}>
        <b>Resolved</b>
        <span>Water leak on 4th Cross</span>
      </Slip>

      <figcaption className="kicker mt-6 flex items-center justify-between gap-4 text-[var(--muted)]">
        <span>Plate I. The city, illustrated</span>
        <span className="hidden xl:inline">Example data, not municipal records</span>
      </figcaption>
    </figure>
  )
}

/** A pinned note on the plate. Decorative; the real status is in the ledger below. */
function Slip({ className, dot, delay, children }) {
  return (
    <motion.div
      aria-hidden="true"
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay, duration: 0.7, ease: 'easeOut' }}
      className={cn('pointer-events-none absolute z-10', className)}
    >
      <div
        className="slip cf-float flex items-center gap-3 px-3.5 py-2.5 text-sm leading-tight [&_b]:block [&_b]:font-bold [&_span]:text-[var(--muted)]"
        style={{ animationDelay: `${delay}s` }}
      >
        <span className="size-2.5 shrink-0 rounded-full" style={{ background: dot }} />
        <span>{children}</span>
      </div>
    </motion.div>
  )
}

/** The six steps of the showcase journey, kept in step with the city. */
function JourneyLedger({ step }) {
  return (
    <ol
      className="grid grid-cols-2 border-y-[1.5px] border-[var(--ink)] sm:grid-cols-3 lg:grid-cols-6"
      aria-label="How a grievance travels"
    >
      {DEMO_STEPS.map((label, index) => {
        const active = index === step
        const done = index < step
        const last = index === DEMO_STEPS.length - 1
        return (
          <li
            key={label}
            className="rule relative flex flex-col gap-1 border-l px-4 py-4 first:border-l-0 max-sm:nth-[2n+1]:border-l-0 sm:max-lg:nth-[3n+1]:border-l-0 lg:py-5"
          >
            <span
              aria-hidden="true"
              className="absolute inset-x-0 top-0 h-[3px] origin-left transition-transform duration-[1600ms] ease-out"
              style={{
                background: last ? '#1f7a45' : 'var(--vermilion)',
                transform: done || active ? 'scaleX(1)' : 'scaleX(0)',
              }}
            />
            <span
              aria-hidden="true"
              className={cn(
                "font-[family-name:var(--serif)] text-2xl italic transition-colors [font-variation-settings:'opsz'_144,'SOFT'_100]",
                active || done ? 'text-[var(--vermilion)]' : 'text-[var(--muted)]/70',
              )}
            >
              {String(index + 1).padStart(2, '0')}
            </span>
            <span
              className={cn(
                'text-[0.85rem] leading-snug transition-colors sm:text-sm',
                active ? 'font-bold text-[var(--ink)]' : 'text-[var(--muted)]',
              )}
            >
              {label}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

export default function LandingPageV4() {
  usePageTitle(null)
  const reduce = useReducedMotion()
  const demo = useDemoCity({ playing: !reduce })
  const rise = (i) => ({
    initial: { opacity: 0, y: 18 },
    animate: { opacity: 1, y: 0 },
    transition: { delay: 0.08 * i, duration: 0.7, ease: [0.2, 0.7, 0.2, 1] },
  })

  return (
    <div className="v4">
      <SkipLink />
      <header className="sticky top-0 z-30 border-b border-[var(--rule)] bg-[var(--paper)]/90 backdrop-blur-md">
        <div className={cn(SECTION, 'flex h-16 items-center justify-between gap-4')}>
          <Wordmark />
          <nav aria-label="Main" className="flex items-center gap-1">
            <a href="#explore" className="nav-link">
              How it works
            </a>
            <a href="#agents" className="nav-link">
              AI agents
            </a>
            <a href="#voices" className="nav-link">
              For citizens
            </a>
            <Link to="/login" className="nav-link !flex">
              Sign in
            </Link>
            <Link
              to="/citizen/new"
              className="btn btn-solid ml-2 max-sm:!hidden !min-h-10 !px-4 !text-[0.95rem]"
            >
              Submit grievance
            </Link>
          </nav>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="outline-none">
        <section className={cn(SECTION, 'pt-10 pb-16 sm:pt-14 lg:pt-16 lg:pb-24')}>
          <div className="grid items-center gap-14 lg:grid-cols-[1.05fr_1fr] lg:gap-16">
            <div>
              <motion.p
                {...rise(0)}
                className="kicker inline-flex items-center gap-2.5 border-y border-[var(--ink)] py-2 text-[var(--ink)]"
              >
                <span className="relative flex size-2">
                  <span className="absolute inline-flex size-full animate-ping rounded-full bg-[var(--vermilion)] opacity-60" />
                  <span className="relative inline-flex size-2 rounded-full bg-[var(--vermilion)]" />
                </span>
                AI governance for a living city
              </motion.p>
              <motion.h1
                {...rise(1)}
                data-hero
                className="mt-7 text-[clamp(3rem,1.5rem+6.4vw,6.4rem)] leading-[0.95] tracking-[-0.035em]"
              >
                A Smarter City Starts With <em className="text-[var(--vermilion)]">Every Voice.</em>
              </motion.h1>
              <motion.p
                {...rise(2)}
                className="mt-7 max-w-xl text-lg leading-relaxed text-[var(--muted)] sm:text-xl"
              >
                CivicFlow AI turns every citizen grievance into a tracked journey through the city:
                understood by AI, checked by people, and delivered to the department that can fix
                it.
              </motion.p>
              <motion.div {...rise(3)} className="mt-9 flex flex-wrap items-center gap-4">
                <Link to="/citizen/new" className="btn btn-solid">
                  Submit Grievance
                  <ArrowRightIcon aria-hidden="true" className="size-4" />
                </Link>
                <a href="#explore" className="btn btn-line">
                  Explore CivicFlow
                </a>
              </motion.div>
              <motion.p {...rise(4)} className="mt-6 text-[0.95rem] text-[var(--muted)]">
                New here?{' '}
                <Link
                  to="/register"
                  className="font-semibold text-[var(--vermilion)] underline underline-offset-4 hover:text-[var(--vermilion-dark)]"
                >
                  Create a free citizen account
                </Link>
              </motion.p>
            </div>

            <motion.div {...rise(2)}>
              <CityPlate demo={demo} />
            </motion.div>
          </div>

          <div className="mt-20 lg:mt-24">
            <JourneyLedger step={demo.step} />
          </div>
        </section>

        <section id="explore" className="scroll-mt-20 pb-20 sm:pb-28">
          <div className={SECTION}>
            <Heading no="01" label="How it works" className="max-w-4xl">
              Open CivicFlow and you are looking at <em>a living city.</em>
            </Heading>
            <div className="rule mt-14 grid border-y-[1.5px] border-[var(--ink)] md:grid-cols-3">
              {STORY.map(({ icon: Icon, title, text }, index) => (
                <motion.div
                  key={title}
                  initial={{ opacity: 0, y: 20 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, margin: '-80px' }}
                  transition={{ delay: index * 0.1, duration: 0.6 }}
                  className="story-col rule border-t p-7 first:border-t-0 sm:p-9 md:border-t-0 md:border-l md:first:border-l-0"
                >
                  <div className="flex items-start justify-between">
                    <span className="story-num text-6xl leading-none">{index + 1}</span>
                    <Icon aria-hidden="true" className="size-6 text-[var(--forest)]" />
                  </div>
                  <h3 className="mt-10 text-2xl leading-tight">{title}</h3>
                  <p className="mt-3 leading-relaxed text-[var(--muted)]">{text}</p>
                </motion.div>
              ))}
            </div>
          </div>
        </section>

        <section id="agents" className="band scroll-mt-20 py-20 sm:py-28">
          <div className={SECTION}>
            <div className="grid gap-8 lg:grid-cols-[1.2fr_1fr] lg:items-end lg:gap-16">
              <Heading no="02" label="The intelligence under the streets" tone="light">
                Five agents. One orchestrated graph. <em>A person always decides.</em>
              </Heading>
              <p className="text-lg leading-relaxed text-[#e4dccb]">
                LangGraph passes each grievance through specialist agents in order. Policies are
                cited from real documents, priority comes from a published calculation, and anything
                uncertain stops for a human.
              </p>
            </div>
            <div className="panel mt-14 p-4 sm:p-8">
              <AgentNetwork demo title="Demonstration of the LangGraph agent pipeline" />
            </div>
          </div>
        </section>

        <section id="voices" className="scroll-mt-20 py-20 sm:py-28">
          <div className={cn(SECTION, 'grid gap-20 lg:grid-cols-2 lg:gap-16')}>
            <div>
              <Heading no="03" label="Every voice">
                Report it the way that <em>suits you.</em>
              </Heading>
              <ul className="mt-10 border-t-[1.5px] border-[var(--ink)]">
                {VOICES.map(({ icon: Icon, title, text }) => (
                  <li
                    key={title}
                    className="ledger-row rule flex items-center gap-5 border-b py-5 pr-3"
                  >
                    <span className="ledger-icon flex size-11 shrink-0 items-center justify-center border-[1.5px] border-[var(--ink)] bg-[var(--card-paper)]">
                      <Icon aria-hidden="true" className="size-5" />
                    </span>
                    <span>
                      <span className="block font-[family-name:var(--serif)] text-xl">{title}</span>
                      <span className="text-[var(--muted)]">{text}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <Heading no="04" label="Every role">
                One city, <em>four ways in.</em>
              </Heading>
              <ul className="mt-10 border-t-[1.5px] border-[var(--ink)]">
                {ROLES.map(({ title, text }, index) => (
                  <li
                    key={title}
                    className="ledger-row rule flex items-baseline gap-5 border-b py-5 pr-3"
                  >
                    <span
                      aria-hidden="true"
                      className="w-8 shrink-0 font-[family-name:var(--serif)] text-xl text-[var(--vermilion)] italic"
                    >
                      {String(index + 1).padStart(2, '0')}
                    </span>
                    <span>
                      <span className="block font-[family-name:var(--serif)] text-xl">{title}</span>
                      <span className="text-[var(--muted)]">{text}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section className="cta bg-[var(--vermilion)] py-20 text-center text-[var(--paper)] sm:py-28">
          <div className={SECTION}>
            <h2 className="mx-auto max-w-4xl text-[clamp(2.2rem,1.4rem+3.6vw,4.8rem)] leading-[1.02]">
              Your street. Your voice. <em>A route to the fix.</em>
            </h2>
            <div className="mt-10 flex flex-wrap justify-center gap-4">
              <Link to="/citizen/new" className="btn btn-on-red">
                Submit Grievance
                <ArrowRightIcon aria-hidden="true" className="size-4" />
              </Link>
              <Link to="/login" className="btn btn-line-on-red">
                Sign in to your portal
              </Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="footer">
        <div
          className={cn(
            SECTION,
            'flex flex-wrap items-center justify-between gap-4 py-10 text-sm text-[#d6cfbf]',
          )}
        >
          <Link to="/" className="flex min-h-11 items-center gap-2.5 text-[var(--paper)]">
            <Mark className="ring-1 ring-[#f3ecdf]/40" />
            <span translate="no" className="font-[family-name:var(--serif)] text-xl">
              CivicFlow <em>AI</em>
            </span>
          </Link>
          <p>Agentic municipal grievance management.</p>
        </div>
      </footer>
    </div>
  )
}
