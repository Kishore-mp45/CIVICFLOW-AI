import { describe, expect, it } from 'vitest'

import { stationStatuses } from '@/components/agents/stations'
import { archetypeFor, displayDepartmentName, isSampleName } from '@/components/city/departments'
import { DEPARTMENT_SLOTS, iso, routeKeyframes, streetRoute } from '@/components/city/iso'

import {
  INTAKE_ROUTE,
  buildMarkers,
  buildRoutes,
  buildSites,
  collectDepartments,
  departmentStats,
  mergeGrievances,
  stageOf,
} from './cityModel'

const complaint = (id, status, extra = {}) => ({
  id,
  reference: `CF-${id}`,
  status,
  description: null,
  category: { id: 1, name: 'Pothole' },
  created_at: `2026-12-0${id}T10:00:00Z`,
  updated_at: `2026-12-0${id}T11:00:00Z`,
  priority_level: 'medium',
  ...extra,
})

const order = (id, complaintId, departmentId, extra = {}) => ({
  id,
  reference: `WO-${id}`,
  complaint_id: complaintId,
  complaint_reference: `CF-${complaintId}`,
  complaint_status: 'ASSIGNED',
  category: { id: 1, name: 'Pothole' },
  department_id: departmentId,
  department_name: departmentId === 1 ? '[SAMPLE] Water Supply' : 'Roads and Potholes',
  status: 'OPEN',
  title: 't',
  summary: 's',
  priority_level: 'high',
  created_at: '2026-12-05T10:00:00Z',
  updated_at: '2026-12-05T10:00:00Z',
  ...extra,
})

describe('departments', () => {
  it('picks a building style from the department name', () => {
    expect(archetypeFor('[SAMPLE] Water Supply')).toBe('water')
    expect(archetypeFor('Street Lighting')).toBe('power')
    expect(archetypeFor('Roads and Potholes')).toBe('roads')
    expect(archetypeFor('Solid Waste Management')).toBe('sanitation')
    expect(archetypeFor('Storm Drainage')).toBe('drainage')
    expect(archetypeFor('Parks and Libraries')).toBe('services')
  })

  it('keeps sample data identifiable while shortening the map label', () => {
    expect(displayDepartmentName('[SAMPLE] Drainage')).toBe('Drainage')
    expect(isSampleName('[SAMPLE] Drainage')).toBe(true)
    expect(isSampleName('Drainage')).toBe(false)
  })
})

describe('streets', () => {
  it('travels along the road grid, never through a block', () => {
    const route = streetRoute([2, 12], [6, 8])
    for (let i = 1; i < route.length; i += 1) {
      const [x1, y1] = route[i - 1]
      const [x2, y2] = route[i]
      expect(x1 === x2 || y1 === y2).toBe(true) // axis-aligned legs only
      if (x1 === x2) expect(x1 % 4).toBe(0) // vertical legs run on a cross street
    }
    expect(route[0]).toEqual([2, 12])
    expect(route.at(-1)).toEqual([6, 8])
  })

  it('gives keyframe times from 0 to 1 at constant speed', () => {
    const frames = routeKeyframes([
      [0, 0],
      [4, 0],
      [4, 4],
    ])
    expect(frames.times).toEqual([0, 0.5, 1])
    expect([frames.x[0], frames.y[0]]).toEqual(iso(0, 0))
  })
})

describe('merging API data', () => {
  it('joins each complaint with its latest work order', () => {
    const grievances = mergeGrievances(
      [complaint(1, 'ASSIGNED'), complaint(2, 'UNDER_REVIEW')],
      [
        order(10, 1, 2, { created_at: '2026-12-01T00:00:00Z' }),
        order(11, 1, 1, { created_at: '2026-12-03T00:00:00Z' }),
      ],
    )
    const first = grievances.find((g) => g.id === 1)
    expect(first.departmentId).toBe(1)
    expect(first.workOrder.id).toBe(11)
    expect(grievances.find((g) => g.id === 2).departmentId).toBeNull()
  })

  it('keeps work orders whose complaint was not fetched', () => {
    const grievances = mergeGrievances([], [order(10, 7, 2, { complaint_status: 'IN_PROGRESS' })])
    expect(grievances).toHaveLength(1)
    expect(grievances[0]).toMatchObject({ id: 7, status: 'IN_PROGRESS', departmentId: 2 })
  })

  it('lists departments from analytics and work orders without duplicates', () => {
    const departments = collectDepartments(
      [order(10, 1, 2)],
      [
        { department_id: 2, department_name: 'Roads and Potholes', count: 3 },
        { department_id: null, department_name: 'Unassigned', count: 1 },
        { department_id: 1, department_name: 'Water Supply', count: 1 },
      ],
    )
    expect(departments.map((d) => d.id)).toEqual([1, 2])
  })
})

describe('the city scene', () => {
  const grievances = mergeGrievances(
    [
      complaint(1, 'PROCESSING'),
      complaint(2, 'UNDER_REVIEW'),
      complaint(3, 'ASSIGNED'),
      complaint(4, 'IN_PROGRESS'),
      complaint(5, 'RESOLVED'),
      complaint(6, 'REJECTED'),
      complaint(7, 'ASSIGNED', { priority_level: 'critical' }),
    ],
    [order(13, 3, 2), order(14, 4, 2), order(15, 5, 2), order(17, 7, 1)],
  )
  const departments = [
    { id: 1, name: 'Water Supply' },
    { id: 2, name: 'Roads and Potholes' },
  ]

  it('maps complaint statuses to city stages', () => {
    expect(stageOf('SUBMITTED')).toBe('processing')
    expect(stageOf('NEEDS_INFO')).toBe('info')
    expect(stageOf('CLOSED')).toBe('resolved')
    expect(stageOf('DUPLICATE')).toBe('closed')
  })

  it('counts a department workload', () => {
    expect(departmentStats(2, grievances)).toMatchObject({
      assigned: 3,
      incoming: 1,
      inProgress: 1,
      pending: 2,
      resolved: 1,
    })
  })

  it('draws the landmarks and only real departments, at most six', () => {
    const many = Array.from({ length: 8 }, (_, i) => ({ id: i + 1, name: `Dept ${i + 1}` }))
    const { sites, overflow } = buildSites(many, [])
    expect(sites.filter((s) => s.kind === 'department')).toHaveLength(DEPARTMENT_SLOTS.length)
    expect(sites.map((s) => s.id)).toEqual(expect.arrayContaining(['hub', 'ai', 'office']))
    expect(overflow.map((d) => d.id)).toEqual([7, 8])
  })

  it('colours a route blue while work is active and green once it is all resolved', () => {
    const { sites } = buildSites(departments, grievances)
    const routes = buildRoutes(sites, grievances)
    expect(routes.find((r) => r.id === 'dept-2').tone).toBe('active')
    const onlyResolved = grievances.filter((g) => g.status === 'RESOLVED')
    const resolvedRoutes = buildRoutes(buildSites(departments, onlyResolved).sites, onlyResolved)
    expect(resolvedRoutes.find((r) => r.id === 'dept-2').tone).toBe('resolved')
  })

  it('places each grievance where its status says it is', () => {
    const { sites } = buildSites(departments, grievances)
    const stages = new Set(['processing', 'review', 'assigned', 'progress', 'resolved'])
    const markers = buildMarkers(sites, grievances, { stages, priorities: new Set() })
    const byId = Object.fromEntries(markers.map((m) => [m.id, m]))
    expect(byId[1]).toMatchObject({ mode: 'travel', path: INTAKE_ROUTE, routeId: 'intake' })
    expect(byId[2]).toMatchObject({ mode: 'park', routeId: 'review' })
    expect(byId[3]).toMatchObject({ mode: 'travel', routeId: 'dept-2' })
    expect(byId[4]).toMatchObject({ mode: 'park', tone: 'progress' })
    expect(byId[5]).toMatchObject({ mode: 'park', tone: 'resolved' })
    expect(byId[6]).toBeUndefined() // rejected: filtered out by default
  })

  it('filters by priority', () => {
    const { sites } = buildSites(departments, grievances)
    const markers = buildMarkers(sites, grievances, {
      stages: new Set(['assigned']),
      priorities: new Set(['critical']),
    })
    expect(markers.map((m) => m.id)).toEqual([7])
  })
})

describe('agent stations', () => {
  it('follows the trace and the human checkpoint', () => {
    const stages = [
      { agent: 'complaint', status: 'completed' },
      { agent: 'verification', status: 'completed' },
      { agent: 'prioritization', status: 'completed' },
      { agent: 'department', status: 'running' },
    ]
    const status = stationStatuses({ stages, runStatus: 'running', complaintStatus: 'PROCESSING' })
    expect(status).toMatchObject({
      input: 'completed',
      complaint: 'completed',
      department: 'running',
      policy: 'running',
      resolution: 'pending',
      hitl: 'pending',
    })
    expect(stationStatuses({ stages, complaintStatus: 'UNDER_REVIEW' }).hitl).toBe('waiting')
    expect(stationStatuses({ stages, complaintStatus: 'ASSIGNED' }).hitl).toBe('completed')
  })
})
