import {
  BotIcon,
  BuildingIcon,
  CheckCircle2Icon,
  CircleDotIcon,
  ClipboardListIcon,
  FilePlus2Icon,
  MessageSquareIcon,
  PlayIcon,
  ShieldAlertIcon,
  UserCheckIcon,
  XCircleIcon,
} from 'lucide-react'

import { ROLE_LABELS } from '@/auth/roles'
import { describeStatus } from '@/utils/status'

const STATUS_ICONS = {
  SUBMITTED: FilePlus2Icon,
  PROCESSING: CircleDotIcon,
  NEEDS_INFO: MessageSquareIcon,
  UNDER_REVIEW: ClipboardListIcon,
  ASSIGNED: UserCheckIcon,
  IN_PROGRESS: PlayIcon,
  RESOLVED: CheckCircle2Icon,
  CLOSED: CheckCircle2Icon,
  REJECTED: XCircleIcon,
  DUPLICATE: CircleDotIcon,
  WITHDRAWN: XCircleIcon,
}

/**
 * Title, icon and colour of one timeline event. The backend records these event types:
 * created, status_change, work_order_assigned, note, resolution and override.
 * An unknown type is shown with its own name instead of being dropped.
 */
export function describeEvent(event) {
  switch (event.event_type) {
    case 'created':
      return { title: 'Complaint submitted', icon: FilePlus2Icon, tone: 'neutral' }
    case 'status_change': {
      const { tone } = describeStatus(event.to_status)
      return {
        title: 'Status changed',
        icon: STATUS_ICONS[event.to_status] ?? CircleDotIcon,
        tone,
        status: event.to_status,
      }
    }
    case 'work_order_assigned':
      return { title: 'Work order assigned', icon: BuildingIcon, tone: 'progress' }
    case 'note':
      return { title: 'Update from the team', icon: MessageSquareIcon, tone: 'info' }
    case 'resolution':
      return { title: 'Work completed', icon: CheckCircle2Icon, tone: 'success' }
    case 'agent_step':
      return { title: event.title, icon: BotIcon, tone: 'info' }
    case 'override':
      return { title: 'Staff decision recorded', icon: ShieldAlertIcon, tone: 'warning' }
    default:
      return {
        title: String(event.event_type ?? 'Update')
          .replaceAll('_', ' ')
          .replace(/^\w/, (c) => c.toUpperCase()),
        icon: CircleDotIcon,
        tone: 'neutral',
      }
  }
}

/** "Department Officer · Roads", "System" for automatic steps, or nothing if unknown. */
export function describeActor(event) {
  if (event.actor_role) {
    const role = ROLE_LABELS[event.actor_role] ?? event.actor_role
    return event.actor_department ? `${role} · ${event.actor_department}` : role
  }
  if (event.event_type === 'agent_step') return 'AI agent'
  return event.event_type === 'status_change' || event.event_type === 'work_order_assigned'
    ? 'System'
    : null
}

/**
 * Adds the AI agent steps that finished (from the workflow trace) to the recorded events,
 * in time order. Only for roles allowed to see AI output. A simulated preview is ignored,
 * because nothing in it really happened.
 */
export function mergeAgentSteps(events, trace) {
  if (!trace || trace.simulated) return events
  const steps = (trace.stages ?? [])
    .filter((stage) => stage.status === 'completed' && stage.created_at)
    .map((stage) => ({
      id: `agent-${stage.agent}`,
      event_type: 'agent_step',
      title: `${stage.title.replace(/^\d+\.\s*/, '')} finished`,
      message: stage.model ? `Model: ${stage.model}` : null,
      visibility: 'internal',
      created_at: stage.created_at,
    }))
  return [...events, ...steps].sort(
    (a, b) =>
      new Date(a.created_at) - new Date(b.created_at) || String(a.id).localeCompare(String(b.id)),
  )
}

/**
 * Files that belong with an event. The API links no file to an event, so this uses what the
 * data does say: files sent with the complaint belong to its submission, and files marked
 * as completion evidence belong to the (last) resolution event.
 */
export function attachmentsByEvent(events, files = []) {
  const result = new Map()
  const created = events.find((e) => e.event_type === 'created')
  const resolution = [...events].reverse().find((e) => e.event_type === 'resolution')
  const submitted = files.filter((f) => f.purpose !== 'completion_evidence')
  const evidence = files.filter((f) => f.purpose === 'completion_evidence')
  if (created && submitted.length) result.set(created.id, submitted)
  if (resolution && evidence.length) result.set(resolution.id, evidence)
  return result
}
