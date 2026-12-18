/* The pipeline stations (the real LangGraph pipeline) and how a trace maps onto them. */
import {
  BookOpenIcon,
  FileCheck2Icon,
  GaugeIcon,
  InboxIcon,
  ScanTextIcon,
  ShieldCheckIcon,
  SignpostIcon,
  UserCheckIcon,
} from 'lucide-react'

export const STATIONS = [
  { id: 'input', title: 'Input', role: 'Multimodal intake', icon: InboxIcon, kind: 'service' },
  {
    id: 'complaint',
    title: 'Complaint Agent',
    role: 'Extraction & category',
    icon: ScanTextIcon,
    kind: 'agent',
  },
  {
    id: 'verification',
    title: 'Verification Agent',
    role: 'Validation',
    icon: ShieldCheckIcon,
    kind: 'agent',
  },
  {
    id: 'prioritization',
    title: 'Prioritization Agent',
    role: 'Impact rating',
    icon: GaugeIcon,
    kind: 'agent',
  },
  {
    id: 'department',
    title: 'Department Agent',
    role: 'Routing',
    icon: SignpostIcon,
    kind: 'agent',
  },
  {
    id: 'resolution',
    title: 'Resolution Agent',
    role: 'Response & work order',
    icon: FileCheck2Icon,
    kind: 'agent',
  },
  {
    id: 'hitl',
    title: 'HITL Approval',
    role: 'Human checkpoint',
    icon: UserCheckIcon,
    kind: 'human',
  },
]
export const POLICY = {
  id: 'policy',
  title: 'Policy RAG',
  role: 'BM25 + BGE-M3, cited',
  icon: BookOpenIcon,
  kind: 'service',
}

export const COLORS = {
  completed: '#1f9d57',
  running: '#1f6fe0',
  waiting: '#d18b0b',
  failed: '#d93a3a',
  pending: '#b6c2d0',
}

export const STATUS_TEXT = {
  completed: 'done',
  running: 'working',
  waiting: 'waiting for a person',
  failed: 'failed',
  pending: 'not started',
}

const APPROVED = new Set(['ASSIGNED', 'IN_PROGRESS', 'RESOLVED', 'CLOSED'])

/** Status of every station from a trace: { stages, runStatus, complaintStatus }. */
export function stationStatuses({ stages = [], runStatus, complaintStatus } = {}) {
  const byAgent = new Map(stages.map((s) => [s.agent, s.status]))
  const out = {}
  const anyStarted = stages.some((s) => s.status && s.status !== 'pending')
  out.input = anyStarted || complaintStatus ? 'completed' : 'pending'
  for (const station of STATIONS) {
    if (station.kind === 'agent') out[station.id] = byAgent.get(station.id) ?? 'pending'
  }
  out.policy =
    out.department === 'completed'
      ? 'completed'
      : out.department === 'running'
        ? 'running'
        : 'pending'
  if (complaintStatus === 'UNDER_REVIEW' || runStatus === 'waiting') out.hitl = 'waiting'
  else if (APPROVED.has(complaintStatus)) out.hitl = 'completed'
  else if (complaintStatus === 'REJECTED') out.hitl = 'failed'
  else out.hitl = 'pending'
  return out
}
