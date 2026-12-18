/*
 * City view: the live grievance map drawn as a miniature city.
 *
 * Data comes from the same role-scoped endpoints as the rest of the portal (complaints, work
 * orders, dashboard analytics), polled every 20 seconds. Nothing here changes data; actions
 * link to the existing work order, review and pipeline pages.
 */
import { AnimatePresence, motion } from 'framer-motion'
import { MinimizeIcon, RefreshCwIcon } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'

import { getDashboardAnalytics } from '@/api/analytics'
import { listComplaints } from '@/api/complaints'
import { listWorkOrders } from '@/api/workOrders'
import { CityScene } from '@/components/city/CityScene'
import { MARKER_COLORS } from '@/components/city/palette'
import { blockCenter, blockEntrance } from '@/components/city/iso'
import { ErrorState, LoadingState } from '@/components/common/states'
import { Button } from '@/components/ui/button'
import { usePageTitle } from '@/hooks/usePageTitle'
import { usePolling } from '@/hooks/usePolling'
import { cn } from '@/lib/utils'

import { DepartmentPanel, GrievancePanel, LandmarkPanel } from './CityPanels'
import {
  DEFAULT_STAGE_FILTER,
  INTAKE_ROUTE,
  LANDMARKS,
  PRIORITIES,
  STAGES,
  buildMarkers,
  buildRoutes,
  buildSites,
  collectDepartments,
  fullJourney,
  journeyToOffice,
  mergeGrievances,
  stageOf,
} from './cityModel'

const POLL_MS = 20000
const MAX_PAGES = 3
const PAGE_SIZE = 100

async function fetchPages(fetchPage) {
  const items = []
  let total = 0
  for (let page = 1; page <= MAX_PAGES; page += 1) {
    const data = await fetchPage({ page, pageSize: PAGE_SIZE })
    items.push(...(data.items ?? []))
    total = data.total ?? items.length
    if (items.length >= total) break
  }
  return { items, truncated: items.length < total, total }
}

function portalLinks(pathname) {
  const officer = pathname.startsWith('/officer')
  const admin = pathname.startsWith('/admin')
  return {
    workOrdersBase: officer ? '/officer' : '/staff',
    reviews: officer ? null : '/staff/reviews',
    pipelineBase: officer ? null : admin ? '/admin' : '/staff',
  }
}

const STAGE_CHIPS = ['processing', 'info', 'review', 'assigned', 'progress', 'resolved', 'closed']
const PRIORITY_LABELS = { critical: 'Critical', high: 'High', medium: 'Medium', low: 'Low' }
const PRIORITY_RINGS = { critical: '#e5484d', high: '#f08c4a' }

/** The whole-city camera: the city with room above for the title and below for the filters. */
const CITY_BOX = [-480, -190, 960, 740]

function Chip({ pressed, onClick, color, ring, children }) {
  return (
    <button
      type="button"
      aria-pressed={pressed}
      onClick={onClick}
      className={cn(
        'inline-flex min-h-9 shrink-0 items-center gap-2 rounded-full border px-3.5 text-sm font-medium whitespace-nowrap transition-all',
        pressed
          ? 'border-transparent bg-card text-foreground shadow-[0_1px_2px_rgb(15_42_74/0.08),0_4px_14px_-6px_rgb(15_42_74/0.25)]'
          : 'border-transparent bg-transparent text-muted-foreground hover:bg-white/60 hover:text-foreground',
      )}
    >
      {color ? (
        <span
          aria-hidden="true"
          className={cn('size-2 rounded-full transition-opacity', !pressed && 'opacity-40')}
          style={{ background: color }}
        />
      ) : null}
      {ring ? (
        <span
          aria-hidden="true"
          className={cn('size-2.5 rounded-full border-2', !pressed && 'opacity-50')}
          style={{ borderColor: ring }}
        />
      ) : null}
      {children}
    </button>
  )
}

let eventCounter = 0

export default function CityDashboardPage() {
  usePageTitle('City view')
  const { pathname } = useLocation()
  const base = portalLinks(pathname)

  const [data, setData] = useState({
    status: 'loading',
    grievances: [],
    departments: [],
    truncated: false,
    error: null,
  })
  const [updatedAt, setUpdatedAt] = useState(null)
  const [refreshing, setRefreshing] = useState(false)
  const [stageFilter, setStageFilter] = useState(() => new Set(DEFAULT_STAGE_FILTER))
  const [priorityFilter, setPriorityFilter] = useState(() => new Set())
  const [selection, setSelection] = useState(null) // { type: 'site'|'grievance', id }
  const [arrivals, setArrivals] = useState({}) // grievance id -> journey path played once
  const [bubbles, setBubbles] = useState([])
  const [events, setEvents] = useState([])
  const seen = useRef(null)
  const [wide] = useState(() => window.matchMedia?.('(min-width: 768px)').matches ?? true)

  const pushBubble = useCallback((bubble) => {
    const id = `b${(eventCounter += 1)}`
    setBubbles((list) => [...list.slice(-3), { ...bubble, id }])
    setTimeout(() => setBubbles((list) => list.filter((b) => b.id !== id)), 6500)
  }, [])

  const pushEvent = useCallback((text) => {
    const id = `e${(eventCounter += 1)}`
    setEvents((list) => [{ id, text }, ...list].slice(0, 4))
    setTimeout(() => setEvents((list) => list.filter((e) => e.id !== id)), 8000)
  }, [])

  /** The whole path a grievance has travelled so far, for "replay" and new arrivals. */
  const playJourney = useCallback(
    (g, siteByDept, message) => {
      const stage = stageOf(g.status)
      const site = g.departmentId != null ? siteByDept.get(g.departmentId) : null
      const reachedDepartment = site && ['assigned', 'progress', 'resolved'].includes(stage)
      const path = reachedDepartment
        ? fullJourney(site)
        : stage === 'review'
          ? journeyToOffice()
          : INTAKE_ROUTE
      const end = reachedDepartment
        ? blockEntrance(...site.slot)
        : stage === 'review'
          ? blockEntrance(...LANDMARKS.office.slot)
          : blockEntrance(...LANDMARKS.ai.slot)
      setArrivals((map) => ({ ...map, [g.id]: path }))
      pushBubble({
        at: blockEntrance(...LANDMARKS.hub.slot),
        z: 40,
        text: `${g.reference} submitted`,
        tone: 'active',
      })
      setTimeout(() => {
        pushBubble({
          at: end,
          z: 70,
          text: message ?? `${g.reference} · ${STAGES[stage].label}`,
          tone: stage === 'resolved' ? 'resolved' : stage === 'review' ? 'review' : 'active',
        })
      }, 7000)
      setTimeout(() => {
        setArrivals((map) => {
          const next = { ...map }
          delete next[g.id]
          return next
        })
      }, 11000)
    },
    [pushBubble],
  )

  /** Spots new grievances and status changes since the last poll, and tells the story. */
  const announceChanges = useCallback(
    (grievances, departments) => {
      const { sites: placed } = buildSites(departments, grievances)
      const siteByDept = new Map(
        placed.filter((s) => s.kind === 'department').map((s) => [s.departmentId, s]),
      )
      const current = new Map(grievances.map((g) => [g.id, g.status]))
      const previous = seen.current
      seen.current = current

      if (previous === null) {
        // First load: play one grievance's whole journey so the city's story is visible.
        const showcase = grievances.find(
          (g) =>
            ['assigned', 'progress', 'resolved'].includes(stageOf(g.status)) &&
            siteByDept.has(g.departmentId),
        )
        if (showcase) {
          const site = siteByDept.get(showcase.departmentId)
          setTimeout(
            () => playJourney(showcase, siteByDept, `${showcase.reference} → ${site.label}`),
            900,
          )
        }
        return
      }

      for (const g of grievances) {
        const before = previous.get(g.id)
        if (before === undefined) {
          playJourney(g, siteByDept)
          pushEvent(`New grievance ${g.reference} entered the city.`)
          continue
        }
        if (before === g.status) continue
        const stage = stageOf(g.status)
        const site = g.departmentId != null ? siteByDept.get(g.departmentId) : null
        if (stage === 'resolved') {
          const where = site ? blockEntrance(...site.slot) : blockEntrance(...LANDMARKS.ai.slot)
          pushBubble({ at: where, z: 70, text: `${g.reference} resolved`, tone: 'resolved' })
          pushEvent(`${g.reference} was resolved${site ? ` by ${site.label}` : ''}.`)
        } else if (stage === 'assigned' && site) {
          playJourney(g, siteByDept, `Incoming: ${g.reference}`)
          pushEvent(`${g.reference} was routed to ${site.label}.`)
        } else if (stage === 'review') {
          pushBubble({
            at: blockEntrance(...LANDMARKS.office.slot),
            z: 70,
            text: `${g.reference} needs review`,
            tone: 'review',
          })
          pushEvent(`${g.reference} is waiting for staff review.`)
        } else {
          pushEvent(`${g.reference}: ${STAGES[stage].label}.`)
        }
      }
    },
    [playJourney, pushBubble, pushEvent],
  )

  const load = useCallback(async () => {
    const [complaints, workOrders, analytics] = await Promise.allSettled([
      fetchPages(listComplaints),
      fetchPages(listWorkOrders),
      getDashboardAnalytics(),
    ])
    if (complaints.status === 'rejected' && workOrders.status === 'rejected') {
      setData((previous) =>
        previous.status === 'ready'
          ? previous
          : { ...previous, status: 'error', error: complaints.reason },
      )
      return
    }
    const c = complaints.status === 'fulfilled' ? complaints.value : { items: [], truncated: false }
    const w = workOrders.status === 'fulfilled' ? workOrders.value : { items: [], truncated: false }
    const a = analytics.status === 'fulfilled' ? analytics.value : null
    const grievances = mergeGrievances(c.items, w.items)
    const departments = collectDepartments(w.items, a?.by_department ?? [])
    setData({
      status: 'ready',
      grievances,
      departments,
      truncated: c.truncated || w.truncated,
      error: null,
    })
    setUpdatedAt(new Date())
    announceChanges(grievances, departments)
  }, [announceChanges])

  const refresh = async () => {
    setRefreshing(true)
    try {
      await load()
    } finally {
      setRefreshing(false)
    }
  }

  useEffect(() => {
    const timer = setTimeout(load, 0)
    return () => clearTimeout(timer)
  }, [load])
  usePolling(load, POLL_MS)

  const { sites, overflow } = useMemo(
    () => buildSites(data.departments, data.grievances),
    [data.departments, data.grievances],
  )
  const siteByDept = useMemo(
    () => new Map(sites.filter((s) => s.kind === 'department').map((s) => [s.departmentId, s])),
    [sites],
  )

  const filters = useMemo(
    () => ({ stages: stageFilter, priorities: priorityFilter }),
    [stageFilter, priorityFilter],
  )
  const routes = useMemo(() => buildRoutes(sites, data.grievances), [sites, data.grievances])
  const markers = useMemo(() => {
    const list = buildMarkers(sites, data.grievances, filters, arrivals)
    // Replayed grievances stay visible even when filtered out.
    const shown = new Set(list.map((m) => m.id))
    for (const id of Object.keys(arrivals)) {
      const g = data.grievances.find((item) => String(item.id) === id)
      if (g && !shown.has(g.id)) {
        list.push(...buildMarkers(sites, [g], { stages: new Set(Object.keys(STAGES)) }, arrivals))
      }
    }
    return list
  }, [sites, data.grievances, filters, arrivals])

  const selectedSite = selection?.type === 'site' ? sites.find((s) => s.id === selection.id) : null
  const selectedGrievance =
    selection?.type === 'grievance' ? data.grievances.find((g) => g.id === selection.id) : null
  const selectedMarker = selectedGrievance
    ? markers.find((m) => m.id === selectedGrievance.id)
    : null

  // The camera goes to the selected building, or to where the selected grievance is heading.
  const focus = selectedSite
    ? blockCenter(...selectedSite.slot)
    : selectedMarker
      ? selectedMarker.path[selectedMarker.path.length - 1]
      : null
  const focusRouteIds = selectedSite
    ? [
        selectedSite.id,
        ...(selectedSite.kind === 'department'
          ? ['intake']
          : selectedSite.id === 'office'
            ? ['review']
            : selectedSite.id === 'hub' || selectedSite.id === 'ai'
              ? ['intake']
              : []),
      ]
    : selectedMarker?.routeId
      ? [selectedMarker.routeId, 'intake']
      : null

  const maxPending = Math.max(
    1,
    ...sites.filter((s) => s.kind === 'department').map((s) => s.stats.pending),
  )

  const count = (stage) => data.grievances.filter((g) => stageOf(g.status) === stage).length
  const summary = [
    {
      label: 'in motion',
      value: count('processing') + count('assigned'),
      color: MARKER_COLORS.assigned,
    },
    { label: 'awaiting review', value: count('review'), color: MARKER_COLORS.review },
    { label: 'in progress', value: count('progress'), color: MARKER_COLORS.progress },
    { label: 'resolved', value: count('resolved'), color: MARKER_COLORS.resolved },
  ]

  const toggle = (setter, value) =>
    setter((set) => {
      const next = new Set(set)
      if (next.has(value)) next.delete(value)
      else next.add(value)
      return next
    })

  const links = {
    workOrders: `${base.workOrdersBase}/work-orders`,
    reviews: base.reviews,
    pipeline: base.pipelineBase ? `${base.pipelineBase}/pipeline` : null,
  }
  const grievanceLinks = selectedGrievance
    ? {
        workOrder: selectedGrievance.workOrder
          ? `${base.workOrdersBase}/work-orders/${selectedGrievance.workOrder.id}`
          : null,
        trace: base.pipelineBase
          ? `${base.pipelineBase}/pipeline?complaintId=${selectedGrievance.id}`
          : null,
      }
    : {}

  if (data.status === 'loading') return <LoadingState label="Building the city" />
  if (data.status === 'error') {
    return <ErrorState error={data.error} title="The city could not be loaded" onRetry={refresh} />
  }

  const close = () => setSelection(null)
  const panel = selectedSite ? (
    selectedSite.kind === 'department' ? (
      <DepartmentPanel
        site={selectedSite}
        share={selectedSite.stats.pending / maxPending}
        links={links}
        onClose={close}
        onSelectGrievance={(g) => setSelection({ type: 'grievance', id: g.id })}
      />
    ) : (
      <LandmarkPanel
        site={selectedSite}
        grievances={data.grievances}
        links={links}
        onClose={close}
        onSelectGrievance={(g) => setSelection({ type: 'grievance', id: g.id })}
      />
    )
  ) : selectedGrievance ? (
    <GrievancePanel
      grievance={selectedGrievance}
      departmentLabel={
        siteByDept.get(selectedGrievance.departmentId)?.label ?? selectedGrievance.departmentName
      }
      links={grievanceLinks}
      onClose={close}
      canReplay={stageOf(selectedGrievance.status) !== 'closed'}
      onReplay={() => playJourney(selectedGrievance, siteByDept)}
    />
  ) : null

  const glass =
    'border border-white/70 bg-white/75 shadow-[0_18px_50px_-24px_rgb(15_42_74/0.45)] backdrop-blur-xl'

  return (
    <div className="relative isolate h-[calc(100svh-4.25rem)] min-h-[560px] overflow-hidden bg-[#d6ebf4] lg:h-svh">
      <CityScene
        className="absolute inset-0 h-full"
        baseBox={CITY_BOX}
        title="Interactive city map of grievances and departments"
        sites={sites}
        routes={routes}
        markers={markers}
        bubbles={bubbles}
        selectedSiteId={selectedSite?.id ?? null}
        selectedMarkerId={selectedGrievance?.id ?? null}
        focusRouteIds={focusRouteIds}
        focus={focus}
        focusShift={wide ? 0.22 : 0}
        onSelectSite={(site) => setSelection({ type: 'site', id: site.id })}
        onSelectMarker={(marker) => setSelection({ type: 'grievance', id: marker.id })}
      />

      {/* Title and live summary, floating over the water */}
      <motion.header
        initial={{ opacity: 0, y: -12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.6, duration: 0.6, ease: 'easeOut' }}
        className={cn(
          'absolute top-3 left-3 z-10 max-w-[calc(100%-6rem)] rounded-3xl px-4 py-3 sm:top-5 sm:left-5 sm:px-5 sm:py-4',
          glass,
        )}
      >
        <p className="flex items-center gap-2 text-xs font-medium text-tone-progress-foreground sm:text-sm">
          <span aria-hidden="true" className="relative flex size-2">
            <span className="absolute inline-flex size-full animate-ping rounded-full bg-teal-500 opacity-60" />
            <span className="relative inline-flex size-2 rounded-full bg-teal-600" />
          </span>
          Live city
          {updatedAt ? (
            <span className="font-normal text-muted-foreground">
              · updated {updatedAt.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
            </span>
          ) : null}
        </p>
        <h1 className="mt-0.5 text-2xl sm:text-3xl">City view</h1>
        <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm" aria-label="City summary">
          {summary.map((item) => (
            <li key={item.label} className="flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="size-2 rounded-full"
                style={{ background: item.color }}
              />
              <span className="font-semibold tabular-nums">{item.value}</span>
              <span className="text-muted-foreground">{item.label}</span>
            </li>
          ))}
        </ul>
        {data.truncated || overflow.length ? (
          <p className="mt-2 max-w-sm text-xs text-muted-foreground">
            {data.truncated ? `Showing the latest ${PAGE_SIZE * MAX_PAGES} records. ` : ''}
            {overflow.length
              ? `More departments than blocks: ${overflow.map((d) => d.name).join(', ')} wait at the AI centre.`
              : ''}
          </p>
        ) : null}
      </motion.header>

      <div className="absolute top-3 right-3 z-10 flex gap-2 sm:top-5 sm:right-5">
        {selection ? (
          <Button
            variant="outline"
            size="icon"
            className={cn('rounded-full', glass)}
            onClick={close}
            aria-label="Show the whole city"
          >
            <MinimizeIcon aria-hidden="true" />
          </Button>
        ) : null}
        <Button
          variant="outline"
          size="icon"
          className={cn('rounded-full', glass)}
          onClick={refresh}
          disabled={refreshing}
          aria-label="Refresh"
        >
          <RefreshCwIcon aria-hidden="true" className={cn(refreshing && 'animate-spin')} />
        </Button>
      </div>

      {/* Live events, under the corner buttons */}
      <div
        className="pointer-events-none absolute top-20 right-3 z-10 flex w-72 max-w-[calc(100%-1.5rem)] flex-col items-end gap-2 sm:right-5"
        aria-live="polite"
      >
        <AnimatePresence>
          {!panel &&
            events.map((event) => (
              <motion.p
                key={event.id}
                layout
                initial={{ opacity: 0, x: 24 }}
                animate={{ opacity: 1, x: 0 }}
                exit={{ opacity: 0 }}
                className={cn('rounded-2xl px-4 py-2.5 text-sm', glass)}
              >
                {event.text}
              </motion.p>
            ))}
        </AnimatePresence>
      </div>

      {/* Filter dock */}
      <motion.div
        role="group"
        aria-label="Filters"
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.9, duration: 0.6, ease: 'easeOut' }}
        className={cn(
          'absolute inset-x-3 bottom-3 z-10 flex flex-col gap-2 rounded-3xl p-2.5 sm:inset-x-5 sm:bottom-5 lg:right-auto lg:max-w-[calc(100%-2.5rem)]',
          panel && 'max-md:hidden md:right-[404px]',
          glass,
        )}
      >
        <div className="flex items-center gap-1.5 overflow-x-auto [scrollbar-width:none]">
          <span className="shrink-0 px-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            Status
          </span>
          {STAGE_CHIPS.map((stage) => (
            <Chip
              key={stage}
              pressed={stageFilter.has(stage)}
              onClick={() => toggle(setStageFilter, stage)}
              color={MARKER_COLORS[stage]}
            >
              {STAGES[stage].label}
            </Chip>
          ))}
        </div>
        <div className="flex items-center gap-1.5 overflow-x-auto [scrollbar-width:none]">
          <span className="shrink-0 px-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            Priority
          </span>
          <Chip pressed={priorityFilter.size === 0} onClick={() => setPriorityFilter(new Set())}>
            All
          </Chip>
          {PRIORITIES.map((level) => (
            <Chip
              key={level}
              pressed={priorityFilter.has(level)}
              onClick={() => toggle(setPriorityFilter, level)}
              ring={PRIORITY_RINGS[level]}
            >
              {PRIORITY_LABELS[level]}
            </Chip>
          ))}
          <span aria-hidden="true" className="mx-1 h-5 w-px shrink-0 bg-border" />
          <span className="flex shrink-0 items-center gap-2 px-1 text-xs text-muted-foreground">
            <span
              aria-hidden="true"
              className="h-0.5 w-5 rounded bg-[repeating-linear-gradient(90deg,#1f6fe0_0_3px,transparent_3px_7px)]"
            />
            Active route
            <span aria-hidden="true" className="ml-2 h-0.5 w-5 rounded bg-[#1f9d57]" />
            Resolved route
          </span>
        </div>
      </motion.div>

      <AnimatePresence>
        {panel ? (
          <motion.aside
            key={selection.type + selection.id}
            initial={{ opacity: 0, x: 40 }}
            animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: 40 }}
            transition={{ type: 'spring', stiffness: 260, damping: 28 }}
            aria-label="Details"
            className={cn(
              'absolute inset-x-3 bottom-3 z-20 max-h-[70%] overflow-y-auto rounded-3xl md:inset-x-auto md:top-5 md:right-5 md:bottom-5 md:max-h-none md:w-[380px]',
              glass,
              'bg-white/90',
            )}
          >
            {panel}
          </motion.aside>
        ) : null}
      </AnimatePresence>
    </div>
  )
}
