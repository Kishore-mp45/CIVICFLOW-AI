// Why the routing rules or a person sent a complaint to staff.
const REASON_LABELS = {
  urgent_hazard: 'Urgent: danger to life',
  possible_hazard: 'Possible hazard',
  low_confidence: 'Low AI confidence',
  poor_evidence: 'Evidence is unclear',
  other_or_multiple_issues: 'Other or multiple issues',
  contradiction: 'Contradiction in report',
  location_problem: 'Check the location',
  missing_factor: 'Priority information missing',
  no_or_multiple_departments: 'Confirm department',
  missing_details: 'Details missing',
  possible_duplicate: 'Possible duplicate',
  details_still_missing: 'Details still missing',
  out_of_jurisdiction: 'Outside jurisdiction',
  unclear_jurisdiction: 'Unclear jurisdiction',
  missing_department: 'No matching department',
  no_department_match: 'No matching department',
  pilot_approval: 'Pilot approval',
  agent_failure: 'AI processing failure',
  work_order_returned: 'Returned work order',
  primary_complaint_closed: 'Linked primary complaint closed',
  reopen_requested: 'Reopen requested',
  multiple_issues: 'Multiple issues',
}

export function reasonLabel(code) {
  return (
    REASON_LABELS[code] ??
    String(code)
      .replaceAll('_', ' ')
      .replace(/^\w/, (c) => c.toUpperCase())
  )
}
