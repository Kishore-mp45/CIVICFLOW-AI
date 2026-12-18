/*
 * Turns complaints, work orders and departments from the API into what the city draws:
 * buildings, routes and grievance markers. Pure functions, so they are easy to test.
 *
 * Where a grievance is in the city follows its complaint status (PROJECT_REQUIREMENTS.md 8.1):
 *   SUBMITTED, PROCESSING  -> travelling from the Citizen Hub to the AI Operations centre
 *   NEEDS_INFO             -> waiting at the Citizen Hub for the citizen's reply
 *   UNDER_REVIEW           -> waiting at the Municipal Office for staff review (HITL)
 *   ASSIGNED               -> travelling from the AI centre to its department
 *   IN_PROGRESS            -> at its department while the work is done
 *   RESOLVED, CLOSED       -> parked at its department, route turned green
 *   REJECTED, DUPLICATE, WITHDRAWN -> off the streets unless the "Closed out" filter is on
 */
import {
  ARCHETYPES,
  archetypeFor,
  displayDepartmentName,
  isSampleName,
} from '@/components/city/departments'
import {
  DEPARTMENT_SLOTS,
  LANDMARK_SLOTS,
  blockEntrance,
  joinRoutes,
  streetRoute,
} from '@/components/city/iso'

export const STAGES = {
  processing: { label: 'Being processed by AI', statuses: ['SUBMITTED', 'PROCESSING'] },
  info: { label: 'Waiting for citizen', statuses: ['NEEDS_INFO'] },
  review: { label: 'Awaiting staff review', statuses: ['UNDER_REVIEW'] },
  assigned: { label: 'On the way to department', statuses: ['ASSIGNED'] },
  progress: { label: 'Work in progress', statuses: ['IN_PROGRESS'] },
  resolved: { label: 'Resolved', statuses: ['RESOLVED', 'CLOSED'] },
  closed: { label: 'Closed out', statuses: ['REJECTED', 'DUPLICATE', 'WITHDRAWN'] },
}

export const DEFAULT_STAGE_FILTER = [
  'processing',
  'info',
  'review',
  'assigned',
  'progress',
  'resolved',
]
export const PRIORITIES = ['critical', 'high', 'medium', 'low']

const STATUS_TO_STAGE = Object.fromEntries(
  Object.entries(STAGES).flatMap(([stage, { statuses }]) => statuses.map((s) => [s, stage])),
)

export function stageOf(status) {
  return STATUS_TO_STAGE[status] ?? 'processing'
}

const RESOLVED_STAGES = new Set(['resolved', 'closed'])

/** How many resolved grievances to keep parked outside each department; the rest are counted. */
const PARKED_RESOLVED_LIMIT = 6

/* ---------- Landmarks ---------- */

export const LANDMARKS = {
  hub: {
    id: 'hub',
    kind: 'hub',
    archetype: 'hub',
    slot: LANDMARK_SLOTS.hub,
    label: 'Citizen Hub',
    accent: '#2b8ae6',
    roof: '#dceeff',
    description: 'Where every grievance enters the city: text, photos, voice or documents.',
  },
  ai: {
    id: 'ai',
    kind: 'ai',
    archetype: 'ai',
    slot: LANDMARK_SLOTS.ai,
    label: 'AI Operations',
    accent: '#14928a',
    roof: '#d5f1ee',
    description:
      'The LangGraph pipeline: five agents extract, verify, prioritise, route and draft the work order.',
  },
  office: {
    id: 'office',
    kind: 'office',
    archetype: 'municipal',
    slot: LANDMARK_SLOTS.office,
    label: 'Municipal Office',
    accent: '#4a5fd1',
    roof: '#e2e6fb',
    description:
      'Municipal Staff review AI decisions here: approve, edit or reject (human in the loop).',
  },
}

const ENTRANCE = {
  hub: blockEntrance(...LANDMARK_SLOTS.hub),
  ai: blockEntrance(...LANDMARK_SLOTS.ai),
  office: blockEntrance(...LANDMARK_SLOTS.office),
}

export const INTAKE_ROUTE = streetRoute(ENTRANCE.hub, ENTRANCE.ai)
export const REVIEW_ROUTE = streetRoute(ENTRANCE.ai, ENTRANCE.office)

/* ---------- Merging API data ---------- */

/**
 * One record per complaint, joined with its latest work order (which carries the department).
 * Work orders whose complaint was not in the fetched page still produce a grievance.
 */
export function mergeGrievances(complaints = [], workOrders = []) {
  const latestOrder = new Map()
  for (const order of workOrders) {
    const previous = latestOrder.get(order.complaint_id)
    if (!previous || new Date(order.created_at) > new Date(previous.created_at)) {
      latestOrder.set(order.complaint_id, order)
    }
  }

  const byId = new Map()
  for (const complaint of complaints) {
    const order = latestOrder.get(complaint.id)
    byId.set(complaint.id, {
      id: complaint.id,
      reference: complaint.reference,
      status: complaint.status,
      priority: complaint.priority_level ?? order?.priority_level ?? null,
      category: complaint.category?.name ?? order?.category?.name ?? null,
      description: complaint.description ?? null,
      createdAt: complaint.created_at,
      updatedAt: complaint.updated_at,
      departmentId: order?.department_id ?? null,
      departmentName: order?.department_name ?? null,
      workOrder: order ?? null,
    })
  }
  for (const order of latestOrder.values()) {
    if (byId.has(order.complaint_id)) continue
    byId.set(order.complaint_id, {
      id: order.complaint_id,
      reference: order.complaint_reference,
      status: order.complaint_status,
      priority: order.priority_level ?? null,
      category: order.category?.name ?? null,
      description: order.summary ?? null,
      createdAt: order.created_at,
      updatedAt: order.updated_at,
      departmentId: order.department_id,
      departmentName: order.department_name,
      workOrder: order,
    })
  }
  return [...byId.values()].sort((a, b) => new Date(b.createdAt) - new Date(a.createdAt))
}

/** Departments seen in work orders or in the dashboard analytics, in a stable order. */
export function collectDepartments(workOrders = [], analyticsDepartments = []) {
  const map = new Map()
  for (const row of analyticsDepartments) {
    if (row.department_id == null) continue
    map.set(row.department_id, { id: row.department_id, name: row.department_name })
  }
  for (const order of workOrders) {
    if (!map.has(order.department_id)) {
      map.set(order.department_id, { id: order.department_id, name: order.department_name })
    }
  }
  return [...map.values()].sort((a, b) => a.id - b.id)
}

/* ---------- Department statistics ---------- */

export function departmentStats(departmentId, grievances) {
  const mine = grievances.filter((g) => g.departmentId === departmentId)
  const resolved = mine.filter((g) => stageOf(g.status) === 'resolved').length
  const incoming = mine.filter((g) => stageOf(g.status) === 'assigned').length
  const inProgress = mine.filter((g) => stageOf(g.status) === 'progress').length
  const closed = mine.filter((g) => stageOf(g.status) === 'closed').length
  const pending = mine.length - resolved - closed
  return { assigned: mine.length, incoming, inProgress, pending, resolved, grievances: mine }
}

/* ---------- Scene building ---------- */

function departmentEntrance(site) {
  return blockEntrance(...site.slot)
}

/** Buildings for the landmarks and up to six departments. Extra departments are listed, not drawn. */
export function buildSites(departments, grievances) {
  const placed = departments.slice(0, DEPARTMENT_SLOTS.length)
  const sites = placed.map((department, index) => {
    const archetype = archetypeFor(department.name)
    const look = ARCHETYPES[archetype]
    const stats = departmentStats(department.id, grievances)
    const label = displayDepartmentName(department.name)
    return {
      id: `dept-${department.id}`,
      kind: 'department',
      departmentId: department.id,
      name: department.name,
      sample: isSampleName(department.name),
      archetype,
      slot: DEPARTMENT_SLOTS[index],
      label,
      accent: look.accent,
      roof: look.roof,
      incoming: stats.incoming,
      incomingLabel: `${stats.incoming} incoming`,
      ariaLabel: `${label} department: ${stats.pending} pending, ${stats.resolved} resolved. Open details.`,
      stats,
    }
  })

  const count = (stage) => grievances.filter((g) => stageOf(g.status) === stage).length
  const landmarks = [
    {
      ...LANDMARKS.hub,
      incoming: count('info'),
      incomingLabel: `${count('info')} waiting for citizens`,
      ariaLabel: 'Citizen Hub. Open details.',
    },
    {
      ...LANDMARKS.ai,
      incoming: count('processing'),
      incomingLabel: `${count('processing')} being processed`,
      ariaLabel: 'AI Operations centre. Open details.',
    },
    {
      ...LANDMARKS.office,
      incoming: count('review'),
      incomingLabel: `${count('review')} awaiting review`,
      ariaLabel: 'Municipal Office review desk. Open details.',
    },
  ]
  return { sites: [...landmarks, ...sites], overflow: departments.slice(DEPARTMENT_SLOTS.length) }
}

export function routeToDepartment(site) {
  return streetRoute(ENTRANCE.ai, departmentEntrance(site))
}

/** Each department's road from the AI centre, coloured by what is happening on it. */
export function buildRoutes(sites, grievances) {
  const count = (stage) => grievances.filter((g) => stageOf(g.status) === stage).length
  const routes = [
    { id: 'intake', path: INTAKE_ROUTE, tone: count('processing') ? 'active' : 'idle' },
    { id: 'review', path: REVIEW_ROUTE, tone: count('review') ? 'review' : 'idle' },
  ]
  for (const site of sites) {
    if (site.kind !== 'department') continue
    const { incoming, inProgress, resolved } = site.stats
    const tone = incoming + inProgress > 0 ? 'active' : resolved > 0 ? 'resolved' : 'idle'
    routes.push({ id: site.id, path: routeToDepartment(site), tone })
  }
  return routes
}

/** A point beside a stop, so grievances waiting at the same place line up instead of stacking. */
function parkingSpot([x, y], index) {
  const side = index % 2 === 0 ? 1 : -1
  const step = Math.ceil(index / 2)
  return [x + side * step * 0.34, y + 0.18]
}

/**
 * Grievance markers. `filters` is { stages: Set, priorities: Set }; an empty priority set
 * means every priority.
 */
export function buildMarkers(sites, grievances, filters, extraPaths = {}) {
  const siteByDept = new Map(
    sites.filter((s) => s.kind === 'department').map((s) => [s.departmentId, s]),
  )
  const visible = grievances.filter((g) => {
    if (filters?.stages && !filters.stages.has(stageOf(g.status))) return false
    if (filters?.priorities?.size && !filters.priorities.has(g.priority)) return false
    return true
  })

  const parkedAt = new Map()
  const travelling = new Map()
  const resolvedShown = new Map()
  const markers = []

  const park = (key, point) => {
    const index = parkedAt.get(key) ?? 0
    parkedAt.set(key, index + 1)
    return [parkingSpot(point, index)]
  }

  for (const g of visible) {
    const stage = stageOf(g.status)
    const site = g.departmentId != null ? siteByDept.get(g.departmentId) : null
    let path
    let mode = 'park'
    let routeId = null

    if (stage === 'processing') {
      path = INTAKE_ROUTE
      mode = 'travel'
      routeId = 'intake'
    } else if (stage === 'info') {
      path = park('hub', ENTRANCE.hub)
    } else if (stage === 'review') {
      path = park('office', ENTRANCE.office)
      routeId = 'review'
    } else if (!site) {
      // Assigned to a department that is not drawn (or not known yet): wait at the AI centre.
      path = park('ai', ENTRANCE.ai)
    } else if (stage === 'assigned') {
      path = routeToDepartment(site)
      mode = 'travel'
      routeId = site.id
    } else {
      if (RESOLVED_STAGES.has(stage)) {
        const shown = resolvedShown.get(site.id) ?? 0
        if (shown >= PARKED_RESOLVED_LIMIT) continue
        resolvedShown.set(site.id, shown + 1)
      }
      path = park(site.id, departmentEntrance(site))
      routeId = site.id
    }

    if (extraPaths[g.id]) {
      // A new arrival plays its whole journey once, from the Citizen Hub.
      path = extraPaths[g.id]
      mode = 'arrive'
    }

    const key = routeId ?? 'none'
    const order = travelling.get(key) ?? 0
    if (mode === 'travel') travelling.set(key, order + 1)

    markers.push({
      id: g.id,
      grievance: g,
      path,
      mode,
      routeId,
      tone: stage,
      priority: g.priority,
      delay: mode === 'travel' ? order * 1.7 : 0,
      label: `Grievance ${g.reference}: ${STAGES[stage].label}${g.priority ? `, ${g.priority} priority` : ''}. Open details.`,
    })
  }
  return markers
}

/** The complete journey of a grievance that has reached a department. */
export function fullJourney(site) {
  return joinRoutes(INTAKE_ROUTE, routeToDepartment(site))
}

export function journeyToOffice() {
  return joinRoutes(INTAKE_ROUTE, REVIEW_ROUTE)
}
