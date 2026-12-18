/*
 * An illustrated city for the landing and sign-in pages: example departments and grievances,
 * with one grievance at a time playing its whole journey on a loop.
 *
 * Everything here is illustration, not municipal data. It is never sent anywhere and never
 * shown inside the portal, where the city is drawn from the API instead.
 */
import { useEffect, useMemo, useState } from 'react'

import { blockEntrance } from '@/components/city/iso'

import {
  DEFAULT_STAGE_FILTER,
  LANDMARKS,
  buildMarkers,
  buildRoutes,
  buildSites,
  fullJourney,
} from './cityModel'

const DEPARTMENTS = [
  { id: 1, name: 'Water Supply' },
  { id: 2, name: 'Roads and Potholes' },
  { id: 3, name: 'Street Lighting' },
  { id: 4, name: 'Sanitation' },
  { id: 5, name: 'Drainage' },
  { id: 6, name: 'Public Services' },
]

const now = Date.now()
const EXAMPLES = [
  [1, 'PROCESSING', null, 'high'],
  [2, 'PROCESSING', null, 'medium'],
  [3, 'ASSIGNED', 1, 'critical'],
  [4, 'ASSIGNED', 2, 'medium'],
  [5, 'ASSIGNED', 3, 'high'],
  [6, 'ASSIGNED', 4, 'low'],
  [7, 'ASSIGNED', 5, 'medium'],
  [8, 'UNDER_REVIEW', null, 'high'],
  [9, 'IN_PROGRESS', 2, 'high'],
  [10, 'IN_PROGRESS', 1, 'medium'],
  [11, 'RESOLVED', 3, 'low'],
  [12, 'RESOLVED', 4, 'medium'],
  [13, 'RESOLVED', 6, 'low'],
  [14, 'RESOLVED', 5, 'medium'],
  [15, 'ASSIGNED', 6, 'medium'],
].map(([id, status, departmentId, priority]) => ({
  id,
  reference: `CF-${1040 + id}`,
  status,
  priority,
  departmentId,
  createdAt: new Date(now - id * 3600e3).toISOString(),
}))

export const DEMO_STEPS = [
  'A citizen reports it',
  'AI agents understand it',
  'It is checked and prioritised',
  'Routed to the right department',
  'The department fixes it',
  'Resolved, route turns green',
]

const STEP_MS = 1900
const SHOWCASE = [
  { departmentId: 1, text: 'Water leak on 4th Cross' },
  { departmentId: 3, text: 'Streetlight out near the clinic' },
  { departmentId: 2, text: 'Pothole on Market Road' },
  { departmentId: 4, text: 'Overflowing bin at the bus stop' },
  { departmentId: 5, text: 'Blocked storm drain' },
]

/** Sites, routes, markers and bubbles for the illustrated city, plus the current story step. */
export function useDemoCity({ playing = true } = {}) {
  const { sites } = useMemo(() => buildSites(DEPARTMENTS, EXAMPLES), [])
  const baseRoutes = useMemo(() => buildRoutes(sites, EXAMPLES), [sites])
  const baseMarkers = useMemo(
    () => buildMarkers(sites, EXAMPLES, { stages: new Set(DEFAULT_STAGE_FILTER) }),
    [sites],
  )
  const [tick, setTick] = useState(0)

  useEffect(() => {
    if (!playing) return undefined
    const timer = setInterval(() => setTick((t) => t + 1), STEP_MS)
    return () => clearInterval(timer)
  }, [playing])

  const cycle = DEMO_STEPS.length + 1
  const story = Math.floor(tick / cycle)
  const step = tick % cycle // the last tick is a short pause before the next story
  const show = SHOWCASE[story % SHOWCASE.length]
  const site = sites.find((s) => s.departmentId === show.departmentId)

  const journey = useMemo(() => fullJourney(site), [site])
  const markers = useMemo(() => {
    if (step >= DEMO_STEPS.length) return baseMarkers
    const resolved = step >= DEMO_STEPS.length - 1
    return [
      ...baseMarkers,
      {
        id: `story-${story}`,
        path: resolved ? [journey[journey.length - 1]] : journey,
        mode: resolved || step >= 4 ? 'park' : 'arrive',
        tone: resolved ? 'resolved' : step >= 4 ? 'progress' : 'assigned',
        priority: 'high',
        speed: 82,
        label: show.text,
      },
    ]
  }, [baseMarkers, journey, step, story, show.text])

  const routes = useMemo(
    () =>
      baseRoutes.map((route) =>
        route.id === site.id && step === DEMO_STEPS.length - 1
          ? { ...route, tone: 'resolved' }
          : route,
      ),
    [baseRoutes, site.id, step],
  )

  const bubbles = []
  if (step === 0 || step === 1) {
    bubbles.push({
      id: `n${story}`,
      at: blockEntrance(...LANDMARKS.hub.slot),
      z: 46,
      text: `New: ${show.text}`,
      tone: 'active',
    })
  }
  if (step === 3 || step === 4) {
    bubbles.push({
      id: `r${story}`,
      at: blockEntrance(...site.slot),
      z: 92,
      text: `Incoming → ${site.label}`,
      tone: 'active',
    })
  }
  if (step === DEMO_STEPS.length - 1) {
    bubbles.push({
      id: `d${story}`,
      at: blockEntrance(...site.slot),
      z: 92,
      text: 'Resolved ✓',
      tone: 'resolved',
    })
  }

  return {
    sites,
    routes,
    markers,
    bubbles,
    step: Math.min(step, DEMO_STEPS.length - 1),
    focusRouteIds: step < DEMO_STEPS.length ? ['intake', site.id] : null,
  }
}
