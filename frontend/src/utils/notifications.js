import {
  AlarmClockIcon,
  CheckCircle2Icon,
  ClipboardListIcon,
  SearchCheckIcon,
  ThumbsUpIcon,
  UserCheckIcon,
} from 'lucide-react'

import { ROLES } from '@/auth/roles'
import { describeStatus } from '@/utils/status'

/**
 * Notification categories. The backend sends only an `event_type`, so the category is worked
 * out here from it: `complaint.<status>` for status changes, plus a few named events.
 * An event type that is not known falls into "updates" instead of being hidden.
 */
export const NOTIFICATION_CATEGORIES = {
  updates: { label: 'Complaint updates', icon: ClipboardListIcon, tone: 'info' },
  verification: { label: 'Verification', icon: SearchCheckIcon, tone: 'warning' },
  approvals: { label: 'Approvals', icon: ThumbsUpIcon, tone: 'warning' },
  assignments: { label: 'Assignments', icon: UserCheckIcon, tone: 'progress' },
  sla: { label: 'SLA alerts', icon: AlarmClockIcon, tone: 'danger' },
  resolutions: { label: 'Resolutions', icon: CheckCircle2Icon, tone: 'success' },
}

// "Under review" goes only to the citizen whose complaint it is. For them it is news about
// their complaint, not an approval they have to give.
const BY_EVENT = {
  'complaint.needs_info': 'verification',
  'complaint.under_review': 'updates',
  duplicate_primary_closed: 'approvals',
  'complaint.assigned': 'assignments',
  work_order_assigned: 'assignments',
  'complaint.resolved': 'resolutions',
  'complaint.closed': 'resolutions',
}

export function categoryOf(eventType) {
  const type = String(eventType ?? '')
  if (BY_EVENT[type]) return BY_EVENT[type]
  if (/(^|[._])sla([._]|$)/.test(type)) return 'sla'
  return 'updates'
}

export function describeNotification(item) {
  const key = categoryOf(item.event_type)
  return { key, ...NOTIFICATION_CATEGORIES[key], title: titleOf(item.event_type) }
}

function titleOf(eventType) {
  if (!eventType) return 'Notification'
  if (eventType.startsWith('complaint.')) {
    return describeStatus(eventType.slice('complaint.'.length).toUpperCase()).label
  }
  if (eventType === 'duplicate_primary_closed') return 'Linked complaint needs review'
  if (eventType === 'work_order_assigned') return 'Work order assigned'
  return String(eventType)
    .replaceAll('_', ' ')
    .replace(/^\w/, (c) => c.toUpperCase())
}

/**
 * Where a notification leads. Citizens open their complaint. Staff and officers have no
 * page for a bare complaint, so they go to the queue that holds it.
 */
export function notificationTarget(role, complaintId) {
  if (!complaintId) return null
  if (role === ROLES.CITIZEN) {
    return { to: `/citizen/complaints/${complaintId}`, label: 'View complaint' }
  }
  if (role === ROLES.OFFICER) {
    return { to: '/officer/work-orders', label: `Work orders (Complaint #${complaintId})` }
  }
  return { to: '/staff/reviews', label: `Review queue (Complaint #${complaintId})` }
}

const relative = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' })

/** "5 minutes ago", "yesterday"; older than a week falls back to the caller's full date. */
export function timeAgo(iso, now = Date.now()) {
  if (!iso) return ''
  const seconds = Math.round((new Date(iso).getTime() - now) / 1000)
  const abs = Math.abs(seconds)
  if (abs < 45) return relative.format(0, 'second')
  if (abs < 3600) return relative.format(Math.round(seconds / 60), 'minute')
  if (abs < 86400) return relative.format(Math.round(seconds / 3600), 'hour')
  if (abs < 7 * 86400) return relative.format(Math.round(seconds / 86400), 'day')
  return null
}
