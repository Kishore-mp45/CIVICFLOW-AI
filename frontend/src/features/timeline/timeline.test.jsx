import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as complaintsApi from '@/api/complaints'
import * as workflowApi from '@/api/workflow'
import { attachmentsByEvent, describeActor, describeEvent, mergeAgentSteps } from '@/utils/timeline'

import { ComplaintTimeline } from './ComplaintTimeline'
import { ComplaintTimelineCard } from './ComplaintTimelineCard'

vi.mock('@/api/complaints', () => ({
  getComplaint: vi.fn(),
  getTimeline: vi.fn(),
  fileUrl: (id) => `/api/v1/files/${id}`,
}))
vi.mock('@/api/workflow', () => ({ getComplaintWorkflowTrace: vi.fn() }))

const EVENTS = [
  {
    id: 1,
    event_type: 'created',
    from_status: null,
    to_status: 'SUBMITTED',
    message: 'Your complaint was received. Its reference is CF-1.',
    visibility: 'public',
    created_at: '2026-12-01T09:00:00Z',
    actor_role: 'citizen',
    actor_department: null,
  },
  {
    id: 2,
    event_type: 'status_change',
    from_status: 'PROCESSING',
    to_status: 'ASSIGNED',
    message: 'Your complaint was assigned to a department.',
    visibility: 'public',
    created_at: '2026-12-01T10:00:00Z',
    actor_role: null,
    actor_department: null,
  },
  {
    id: 3,
    event_type: 'note',
    from_status: null,
    to_status: null,
    message: 'Crew booked for Friday.',
    visibility: 'internal',
    created_at: '2026-12-02T08:00:00Z',
    actor_role: 'officer',
    actor_department: 'Roads',
  },
  {
    id: 4,
    event_type: 'resolution',
    from_status: null,
    to_status: null,
    message: 'Pothole filled.',
    visibility: 'public',
    created_at: '2026-12-03T08:00:00Z',
    actor_role: 'officer',
    actor_department: 'Roads',
  },
]
const FILES = [
  { id: 10, original_name: 'before.jpg', size_bytes: 2048, purpose: 'complaint' },
  { id: 11, original_name: 'after.jpg', size_bytes: 4096, purpose: 'completion_evidence' },
]

describe('timeline helpers', () => {
  it('names each recorded event type', () => {
    expect(describeEvent(EVENTS[0]).title).toBe('Complaint submitted')
    expect(describeEvent(EVENTS[1])).toMatchObject({
      title: 'Status changed',
      status: 'ASSIGNED',
    })
    expect(describeEvent(EVENTS[3]).title).toBe('Work completed')
  })

  it('shows an unknown event type instead of hiding it', () => {
    expect(describeEvent({ event_type: 'something_new' }).title).toBe('Something new')
  })

  it('describes who acted, without a name or an email', () => {
    expect(describeActor(EVENTS[2])).toBe('Department Officer · Roads')
    expect(describeActor(EVENTS[1])).toBe('System')
    expect(describeActor(EVENTS[3])).toBe('Department Officer · Roads')
  })

  it('ties submitted files to the submission and evidence to the resolution', () => {
    const map = attachmentsByEvent(EVENTS, FILES)
    expect(map.get(1).map((f) => f.id)).toEqual([10])
    expect(map.get(4).map((f) => f.id)).toEqual([11])
    expect(map.has(2)).toBe(false)
  })

  it('merges finished agent steps in time order and ignores a simulated preview', () => {
    const trace = {
      simulated: false,
      stages: [
        {
          agent: 'verification',
          title: '2. Verification Agent',
          status: 'completed',
          model: 'm1',
          created_at: '2026-12-01T09:30:00Z',
        },
        { agent: 'department', title: '4. Department Agent', status: 'waiting', created_at: null },
      ],
    }
    const merged = mergeAgentSteps(EVENTS, trace)
    expect(merged.map((e) => e.id)).toEqual([1, 'agent-verification', 2, 3, 4])
    expect(merged[1].title).toBe('Verification Agent finished')
    expect(mergeAgentSteps(EVENTS, { ...trace, simulated: true })).toBe(EVENTS)
    expect(mergeAgentSteps(EVENTS, null)).toBe(EVENTS)
  })
})

describe('ComplaintTimeline', () => {
  it('lists every event in order with time, responsible party, remark and attachments', () => {
    render(<ComplaintTimeline events={EVENTS} files={FILES} />)
    // Only the top-level entries: attachment lists nested inside an entry are not counted.
    const items = Array.from(screen.getByRole('list', { name: 'Complaint timeline' }).children)
    expect(items).toHaveLength(4)
    expect(items[1]).toHaveTextContent('Status changed')
    expect(items[1]).toHaveTextContent('Assigned')
    expect(items[0]).toHaveTextContent('Complaint submitted')
    expect(items[0]).toHaveTextContent('before.jpg')
    expect(items[2]).toHaveTextContent('Crew booked for Friday.')
    expect(items[2]).toHaveTextContent('Department Officer · Roads')
    expect(items[2]).toHaveTextContent('Internal')
    expect(items[3]).toHaveTextContent('Work completed')
    expect(items[3]).toHaveTextContent('after.jpg')
    expect(items[3]).toHaveTextContent('Latest')
    expect(items[3]).toHaveAttribute('aria-current', 'step')
    expect(screen.getByRole('link', { name: /after\.jpg/ })).toHaveAttribute(
      'href',
      '/api/v1/files/11',
    )
  })

  it('says so when there are no updates', () => {
    render(<ComplaintTimeline events={[]} />)
    expect(screen.getByText('No updates have been recorded yet.')).toBeInTheDocument()
  })
})

describe('ComplaintTimelineCard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    complaintsApi.getComplaint.mockResolvedValue({ id: 5, status: 'IN_PROGRESS', files: FILES })
    complaintsApi.getTimeline.mockResolvedValue(EVENTS)
  })

  it('loads the complaint timeline and adds AI steps for staff views', async () => {
    workflowApi.getComplaintWorkflowTrace.mockResolvedValue({
      simulated: false,
      stages: [
        {
          agent: 'complaint',
          title: '1. Complaint Agent',
          status: 'completed',
          created_at: '2026-12-01T09:10:00Z',
        },
      ],
    })
    render(<ComplaintTimelineCard complaintId={5} includeAgentSteps />)
    expect(await screen.findByText('Complaint Agent finished')).toBeInTheDocument()
    expect(screen.getByText('Work completed')).toBeInTheDocument()
    expect(complaintsApi.getTimeline).toHaveBeenCalledWith(5)
  })

  it('does not ask for AI steps unless told to, and shows recorded events if they fail', async () => {
    render(<ComplaintTimelineCard complaintId={5} />)
    expect(await screen.findByText('Work completed')).toBeInTheDocument()
    expect(workflowApi.getComplaintWorkflowTrace).not.toHaveBeenCalled()
  })

  it('still shows recorded events when the trace cannot be read', async () => {
    workflowApi.getComplaintWorkflowTrace.mockRejectedValue(new Error('forbidden'))
    render(<ComplaintTimelineCard complaintId={5} includeAgentSteps />)
    expect(await screen.findByText('Work completed')).toBeInTheDocument()
  })

  it('shows an error with a retry when the timeline cannot be loaded', async () => {
    complaintsApi.getTimeline.mockRejectedValue(new Error('down'))
    render(
      <MemoryRouter>
        <ComplaintTimelineCard complaintId={5} />
      </MemoryRouter>,
    )
    await waitFor(() => expect(screen.getByText('The timeline could not be loaded')).toBeVisible())
  })
})
