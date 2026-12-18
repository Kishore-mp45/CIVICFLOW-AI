/*
 * The public landing page (design v3, "living smart city").
 * The hero city is an illustration (features/city/useDemoCity.js), not municipal data.
 */
import {
  motion,
  useMotionValue,
  useReducedMotion,
  useScroll,
  useSpring,
  useTransform,
} from 'framer-motion'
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
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { AgentNetwork } from '@/components/agents/AgentNetwork'
import { CityScene } from '@/components/city/CityScene'
import { Brand } from '@/components/layout/Brand'
import { SkipLink } from '@/components/layout/SkipLink'
import { Button } from '@/components/ui/button'
import { DEMO_STEPS, useDemoCity } from '@/features/city/useDemoCity'
import { usePageTitle } from '@/hooks/usePageTitle'
import { cn } from '@/lib/utils'

const SECTION = 'mx-auto w-full max-w-6xl px-5 sm:px-8'

const NAV_LINK =
  'hidden min-h-11 items-center rounded-full px-3 text-[0.95rem] font-medium text-foreground/70 transition-colors hover:text-foreground md:flex'

const STORY = [
  {
    icon: Building2Icon,
    color: '#4a5fd1',
    title: 'Buildings are departments',
    text: 'Water, roads, lighting, sanitation: each department has its own building, with its live workload on the door.',
  },
  {
    icon: SparklesIcon,
    color: '#1f6fe0',
    title: 'Markers are grievances',
    text: 'Every report becomes a glowing marker. You can follow it from the Citizen Hub to the team fixing it.',
  },
  {
    icon: RouteIcon,
    color: '#1f9d57',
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

/**
 * Whole-city frames for the hero. On wide screens the city sits on the right with open water
 * behind the copy on the left; on narrow ones it sits low, under the copy.
 */
const HERO_BOX_WIDE = [-1010, -250, 1440, 830]
const HERO_BOX_NARROW = [-470, -900, 940, 1500]

function useWide() {
  const query = '(min-width: 1024px)'
  const [wide, setWide] = useState(() =>
    typeof window === 'undefined' || !window.matchMedia ? true : window.matchMedia(query).matches,
  )
  useEffect(() => {
    if (!window.matchMedia) return undefined
    const list = window.matchMedia(query)
    const onChange = () => setWide(list.matches)
    list.addEventListener('change', onChange)
    return () => list.removeEventListener('change', onChange)
  }, [])
  return wide
}

/**
 * The full-screen hero city. It flies in on load, leans gently towards the pointer, and sinks
 * away as the page scrolls.
 */
function HeroCity({ demo, scrollYProgress }) {
  const reduce = useReducedMotion()
  const wide = useWide()
  const px = useMotionValue(0)
  const py = useMotionValue(0)
  const sx = useSpring(px, { stiffness: 50, damping: 18 })
  const sy = useSpring(py, { stiffness: 50, damping: 18 })
  const sinkY = useTransform(scrollYProgress, [0, 1], [0, 160])
  const sinkScale = useTransform(scrollYProgress, [0, 1], [1, 1.12])

  useEffect(() => {
    if (reduce) return undefined
    const onMove = (event) => {
      px.set((event.clientX / window.innerWidth - 0.5) * -26)
      py.set((event.clientY / window.innerHeight - 0.5) * -16)
    }
    window.addEventListener('pointermove', onMove)
    return () => window.removeEventListener('pointermove', onMove)
  }, [reduce, px, py])

  return (
    <motion.div
      aria-hidden="true"
      style={reduce ? undefined : { y: sinkY, scale: sinkScale }}
      className="absolute inset-0"
    >
      <motion.div style={reduce ? undefined : { x: sx, y: sy }} className="absolute -inset-8">
        <CityScene
          className="h-full"
          fit="cover"
          baseBox={wide ? HERO_BOX_WIDE : HERO_BOX_NARROW}
          sites={demo.sites}
          routes={demo.routes}
          markers={demo.markers}
          bubbles={demo.bubbles}
          focusRouteIds={demo.focusRouteIds}
        />
      </motion.div>
    </motion.div>
  )
}

/** The six steps of the showcase journey, kept in step with the city. */
function JourneySteps({ step }) {
  return (
    <ol
      className="mx-auto grid max-w-5xl grid-cols-3 gap-x-5 gap-y-3 rounded-3xl border border-white/70 bg-white/70 px-5 py-4 shadow-[0_24px_60px_-30px_rgb(15_42_74/0.45)] backdrop-blur-xl lg:grid-cols-6"
      aria-label="How a grievance travels"
    >
      {DEMO_STEPS.map((label, index) => {
        const active = index === step
        const done = index < step
        return (
          <li key={label} className="flex flex-col gap-2">
            <span aria-hidden="true" className="h-1 overflow-hidden rounded-full bg-slate-200">
              <motion.span
                className={cn(
                  'block h-full rounded-full',
                  index === DEMO_STEPS.length - 1 ? 'bg-[#1f9d57]' : 'bg-primary',
                )}
                initial={false}
                animate={{ width: done || active ? '100%' : '0%' }}
                transition={{ duration: active ? 1.6 : 0.3, ease: 'easeOut' }}
              />
            </span>
            <span
              className={cn(
                'text-[0.8rem] leading-snug transition-colors sm:text-sm',
                active ? 'font-semibold text-foreground' : 'text-muted-foreground',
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

function FloatingNote({ className, dot, title, text, delay }) {
  return (
    <motion.div
      aria-hidden="true"
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay, duration: 0.7, ease: 'easeOut' }}
      className={cn('pointer-events-none absolute z-10 hidden lg:block', className)}
    >
      <div
        className="cf-float flex items-center gap-3 rounded-2xl border border-white/80 bg-white/80 px-4 py-3 shadow-[0_18px_40px_-20px_rgb(15_42_74/0.35)] backdrop-blur-md"
        style={{ animationDelay: `${delay}s` }}
      >
        <span className="size-2.5 rounded-full" style={{ background: dot }} />
        <span className="text-sm leading-tight">
          <span className="block font-semibold">{title}</span>
          <span className="text-muted-foreground">{text}</span>
        </span>
      </div>
    </motion.div>
  )
}

export default function LandingPage() {
  usePageTitle(null)
  const reduce = useReducedMotion()
  const demo = useDemoCity({ playing: !reduce })
  const heroRef = useRef(null)
  const { scrollYProgress: heroProgress } = useScroll({
    target: heroRef,
    offset: ['start start', 'end start'],
  })
  const copyOpacity = useTransform(heroProgress, [0, 0.45], [1, 0])
  const copyY = useTransform(heroProgress, [0, 0.45], [0, -60])
  const rise = (i) => ({
    initial: { opacity: 0, y: 18 },
    animate: { opacity: 1, y: 0 },
    transition: { delay: 0.08 * i, duration: 0.7, ease: [0.2, 0.7, 0.2, 1] },
  })

  return (
    <div className="min-h-svh bg-background">
      <SkipLink />
      <header className="sticky top-0 z-30 border-b border-transparent bg-white/70 backdrop-blur-xl supports-[backdrop-filter]:bg-white/60">
        <div className={cn(SECTION, 'flex h-16 items-center justify-between gap-4')}>
          <Brand />
          <nav aria-label="Main" className="flex items-center gap-1">
            <a href="#explore" className={NAV_LINK}>
              How it works
            </a>
            <a href="#agents" className={NAV_LINK}>
              AI agents
            </a>
            <a href="#voices" className={NAV_LINK}>
              For citizens
            </a>
            <Link
              to="/login"
              className="flex min-h-11 items-center rounded-full px-3 text-[0.95rem] font-medium text-foreground/80 hover:text-foreground"
            >
              Sign in
            </Link>
            <Button asChild className="ml-1 hidden rounded-full sm:inline-flex">
              <Link to="/citizen/new">Submit grievance</Link>
            </Button>
          </nav>
        </div>
      </header>

      <main id="main-content" tabIndex={-1} className="outline-none">
        <section
          ref={heroRef}
          className="relative isolate flex h-[calc(100svh-4rem)] min-h-[620px] flex-col overflow-hidden bg-[#d6ebf4]"
        >
          <HeroCity demo={demo} scrollYProgress={heroProgress} />
          {/* Haze over the far water so the headline reads cleanly, and a fade into the page. */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 top-0 h-[62%] bg-[linear-gradient(180deg,#ffffff_0%,rgb(255_255_255/0.92)_45%,transparent_100%)] lg:inset-y-0 lg:right-auto lg:h-auto lg:w-[58%] lg:bg-[linear-gradient(90deg,#ffffff_0%,rgb(255_255_255/0.9)_50%,transparent_100%)]"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-x-0 bottom-0 h-40 bg-gradient-to-t from-background via-background/60 to-transparent"
          />
          <p className="sr-only">
            Illustration: a miniature city on a lake where grievances travel as glowing markers from
            the Citizen Hub, through the AI operations centre, to department buildings.
          </p>

          <motion.div
            style={reduce ? undefined : { opacity: copyOpacity, y: copyY }}
            className={cn(
              SECTION,
              'relative z-10 pt-[clamp(2rem,7vh,5rem)] text-center lg:flex lg:flex-1 lg:flex-col lg:justify-center lg:pt-0 lg:pb-32 lg:text-left',
            )}
          >
            <motion.p
              {...rise(0)}
              className="mx-auto inline-flex items-center gap-2 self-start lg:mx-0 rounded-full border border-border bg-white/80 px-3.5 py-1.5 text-sm font-medium text-muted-foreground shadow-sm"
            >
              <span className="relative flex size-2">
                <span className="absolute inline-flex size-full animate-ping rounded-full bg-teal-500 opacity-60" />
                <span className="relative inline-flex size-2 rounded-full bg-teal-600" />
              </span>
              AI governance for a living city
            </motion.p>
            <motion.h1
              {...rise(1)}
              data-hero
              className="mx-auto mt-6 max-w-4xl text-[clamp(2.4rem,1.3rem+4.2vw,4.5rem)] lg:mx-0 lg:max-w-[36rem] leading-[1.02] font-semibold tracking-[-0.035em]"
            >
              A Smarter City Starts With{' '}
              <span className="bg-gradient-to-r from-[#1764d8] to-[#0f9488] bg-clip-text text-transparent">
                Every Voice.
              </span>
            </motion.h1>
            <motion.p
              {...rise(2)}
              className="mx-auto mt-5 max-w-2xl text-lg text-muted-foreground sm:text-xl lg:mx-0 lg:max-w-md"
            >
              CivicFlow AI turns every citizen grievance into a tracked journey through the city:
              understood by AI, checked by people, and delivered to the department that can fix it.
            </motion.p>
            <motion.div
              {...rise(3)}
              className="mt-8 flex flex-wrap items-center justify-center gap-3 lg:justify-start"
            >
              <Button
                asChild
                size="lg"
                className="h-12 rounded-full px-6 text-base shadow-[0_12px_30px_-12px_rgb(23_100_216/0.7)]"
              >
                <Link to="/citizen/new">
                  Submit Grievance
                  <ArrowRightIcon aria-hidden="true" data-icon="inline-end" />
                </Link>
              </Button>
              <Button
                asChild
                variant="outline"
                size="lg"
                className="h-12 rounded-full bg-white/80 px-6 text-base"
              >
                <a href="#explore">Explore CivicFlow</a>
              </Button>
            </motion.div>
            <motion.p {...rise(4)} className="mt-4 text-sm text-muted-foreground">
              New here?{' '}
              <Link
                to="/register"
                className="font-medium text-primary underline-offset-4 hover:underline"
              >
                Create a free citizen account
              </Link>
            </motion.p>
          </motion.div>

          <FloatingNote
            className="top-[12%] left-[46%]"
            dot="#1f6fe0"
            title="New grievance"
            text="Pothole on Market Road"
            delay={2.2}
          />
          <FloatingNote
            className="top-[18%] right-[3%]"
            dot="#0f9488"
            title="Routed by AI in 2.4s"
            text="Roads and Potholes"
            delay={2.8}
          />
          <FloatingNote
            className="right-[4%] bottom-[30%]"
            dot="#1f9d57"
            title="Resolved"
            text="Water leak on 4th Cross"
            delay={3.4}
          />

          <div className="relative z-10 mt-auto px-4 pb-5 sm:px-8 sm:pb-8">
            <JourneySteps step={demo.step} />
          </div>
        </section>

        <section id="explore" className="scroll-mt-20 py-20 sm:py-28">
          <div className={SECTION}>
            <p className="text-sm font-semibold tracking-wider text-primary uppercase">
              How it works
            </p>
            <h2 className="mt-3 max-w-3xl text-[clamp(1.9rem,1.3rem+2vw,3rem)] leading-tight tracking-[-0.025em]">
              Open CivicFlow and you are looking at a living city.
            </h2>
            <div className="mt-12 grid gap-10 md:grid-cols-3">
              {STORY.map(({ icon: Icon, color, title, text }, index) => (
                <motion.div
                  key={title}
                  initial={{ opacity: 0, y: 20 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, margin: '-80px' }}
                  transition={{ delay: index * 0.1, duration: 0.6 }}
                >
                  <span
                    className="flex size-11 items-center justify-center rounded-2xl"
                    style={{ background: `${color}14`, color }}
                  >
                    <Icon aria-hidden="true" className="size-5" />
                  </span>
                  <h3 className="mt-4 text-xl">{title}</h3>
                  <p className="mt-2 text-muted-foreground">{text}</p>
                </motion.div>
              ))}
            </div>
          </div>
        </section>

        <section
          id="agents"
          className="scroll-mt-20 bg-[linear-gradient(180deg,#f6f8fb_0%,#eef4fb_100%)] py-20 sm:py-28"
        >
          <div className={SECTION}>
            <div className="mx-auto max-w-3xl text-center">
              <p className="text-sm font-semibold tracking-wider text-[#0f7c74] uppercase">
                The intelligence under the streets
              </p>
              <h2 className="mt-3 text-[clamp(1.9rem,1.3rem+2vw,3rem)] leading-tight tracking-[-0.025em]">
                Five agents. One orchestrated graph. A person always decides.
              </h2>
              <p className="mt-4 text-lg text-muted-foreground">
                LangGraph passes each grievance through specialist agents in order. Policies are
                cited from real documents, priority comes from a published calculation, and anything
                uncertain stops for a human.
              </p>
            </div>
            <div className="mt-12 rounded-[2rem] border border-white bg-white/70 p-4 shadow-[0_40px_80px_-50px_rgb(15_42_74/0.45)] backdrop-blur sm:p-8">
              <AgentNetwork demo title="Demonstration of the LangGraph agent pipeline" />
            </div>
          </div>
        </section>

        <section id="voices" className="scroll-mt-20 py-20 sm:py-28">
          <div className={cn(SECTION, 'grid gap-14 lg:grid-cols-2')}>
            <div>
              <p className="text-sm font-semibold tracking-wider text-primary uppercase">
                Every voice
              </p>
              <h2 className="mt-3 text-[clamp(1.9rem,1.3rem+2vw,2.75rem)] leading-tight tracking-[-0.025em]">
                Report it the way that suits you.
              </h2>
              <ul className="mt-8 flex flex-col divide-y divide-border">
                {VOICES.map(({ icon: Icon, title, text }) => (
                  <li key={title} className="flex items-center gap-4 py-4">
                    <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-accent text-accent-foreground">
                      <Icon aria-hidden="true" className="size-5" />
                    </span>
                    <span>
                      <span className="block font-semibold">{title}</span>
                      <span className="text-muted-foreground">{text}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <p className="text-sm font-semibold tracking-wider text-[#0f7c74] uppercase">
                Every role
              </p>
              <h2 className="mt-3 text-[clamp(1.9rem,1.3rem+2vw,2.75rem)] leading-tight tracking-[-0.025em]">
                One city, four ways in.
              </h2>
              <ul className="mt-8 flex flex-col divide-y divide-border">
                {ROLES.map(({ title, text }) => (
                  <li key={title} className="py-4">
                    <span className="block font-semibold">{title}</span>
                    <span className="text-muted-foreground">{text}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <section className="pb-24">
          <div className={SECTION}>
            <div className="relative overflow-hidden rounded-[2rem] bg-[linear-gradient(120deg,#eaf2fd_0%,#e3f5f2_100%)] px-6 py-14 text-center sm:px-12">
              <h2 className="mx-auto max-w-2xl text-[clamp(1.75rem,1.2rem+1.8vw,2.5rem)] leading-tight tracking-[-0.02em]">
                Your street. Your voice. A route to the fix.
              </h2>
              <div className="mt-8 flex flex-wrap justify-center gap-3">
                <Button asChild size="lg" className="h-12 rounded-full px-6 text-base">
                  <Link to="/citizen/new">
                    Submit Grievance
                    <ArrowRightIcon aria-hidden="true" data-icon="inline-end" />
                  </Link>
                </Button>
                <Button
                  asChild
                  variant="outline"
                  size="lg"
                  className="h-12 rounded-full bg-white/80 px-6 text-base"
                >
                  <Link to="/login">Sign in to your portal</Link>
                </Button>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-border bg-white">
        <div
          className={cn(
            SECTION,
            'flex flex-wrap items-center justify-between gap-4 py-8 text-sm text-muted-foreground',
          )}
        >
          <Brand />
          <p>Agentic municipal grievance management.</p>
        </div>
      </footer>
    </div>
  )
}
