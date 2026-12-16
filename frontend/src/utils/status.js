/**
 * Complaint statuses and their display (PROJECT_REQUIREMENTS.md, Section 8.1).
 * The codes come from the backend; the wording here is plain language for every role.
 * `tone` picks one of the verified colour pairs in index.css. The label always carries the
 * meaning, so colour is never the only signal.
 */
export const COMPLAINT_STATUSES = {
  SUBMITTED: { label: 'Submitted', tone: 'neutral' },
  PROCESSING: { label: 'Being processed', tone: 'info' },
  NEEDS_INFO: { label: 'Needs information', tone: 'warning' },
  UNDER_REVIEW: { label: 'Under review', tone: 'warning' },
  ASSIGNED: { label: 'Assigned', tone: 'progress' },
  IN_PROGRESS: { label: 'In progress', tone: 'progress' },
  RESOLVED: { label: 'Resolved', tone: 'success' },
  CLOSED: { label: 'Closed', tone: 'success' },
  REJECTED: { label: 'Rejected', tone: 'danger' },
  DUPLICATE: { label: 'Duplicate', tone: 'neutral' },
  WITHDRAWN: { label: 'Withdrawn', tone: 'neutral' },
}

/** Unknown codes are shown as received instead of hiding them. */
export function describeStatus(code) {
  return COMPLAINT_STATUSES[code] ?? { label: String(code ?? 'Unknown'), tone: 'neutral' }
}
