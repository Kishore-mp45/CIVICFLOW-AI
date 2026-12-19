import { priorityLabel } from '@/utils/priority'

/*
 * Turns the changes saved with a review decision into readable rows: names instead of IDs,
 * and labels instead of field codes. The server stores what the reviewer changed, so the
 * keys depend on the decision (edit, assign manually, duplicate, request information).
 */

const LABELS = {
  category_id: 'Category',
  department_id: 'Department',
  priority_level: 'Priority',
  area_id: 'Area',
  work_order_title: 'Work order title',
  work_order_summary: 'Work order summary',
  title: 'Work order title',
  summary: 'Work order summary',
  site_inspection: 'Site inspection',
  primary_complaint_id: 'Original complaint',
  question: 'Question to the citizen',
}

function humanize(code) {
  const text = String(code).replaceAll('_', ' ').trim()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

function describeRating(value) {
  if (value && typeof value === 'object') {
    if (value.rating) return humanize(value.rating)
    if (value.numeric_value != null) return `${Math.round(Number(value.numeric_value) * 100)}%`
    return 'Changed'
  }
  return humanize(value)
}

function describeValue(key, value, names) {
  if (value === true) return key === 'site_inspection' ? 'Requested' : 'Yes'
  if (value === false) return 'No'
  if (key === 'category_id') {
    return names.categories.get(value) ?? 'A category that is no longer active'
  }
  if (key === 'department_id') {
    return names.departments.get(value) ?? 'A department that is no longer active'
  }
  if (key === 'priority_level') return priorityLabel(value)
  if (key === 'primary_complaint_id') return names.complaints.get(value) ?? 'Another complaint'
  if (key === 'area_id') return 'Changed'
  if (value && typeof value === 'object') return 'Changed'
  return String(value)
}

/**
 * Returns [{ label, value }] for the saved edits.
 * `lookups` holds { categories, departments, complaints }: lists of { id, name or reference }.
 */
export function describeReviewEdits(edits, lookups = {}) {
  if (!edits || typeof edits !== 'object') return []
  const toMap = (items, field = 'name') =>
    new Map((items ?? []).map((item) => [item.id, item[field]]))
  const names = {
    categories: toMap(lookups.categories),
    departments: toMap(lookups.departments),
    complaints: toMap(lookups.complaints, 'reference'),
  }

  const rows = []
  for (const [key, value] of Object.entries(edits)) {
    if (value === null || value === undefined || value === '') continue
    if (key === 'work_order_draft' && typeof value === 'object') {
      for (const [draftKey, draftValue] of Object.entries(value)) {
        if (draftValue === null || draftValue === undefined || draftValue === '') continue
        rows.push({
          label: LABELS[draftKey] ?? `Work order ${humanize(draftKey).toLowerCase()}`,
          value: describeValue(draftKey, draftValue, names),
        })
      }
      continue
    }
    if ((key === 'factor_ratings' || key === 'factors') && typeof value === 'object') {
      for (const [factor, rating] of Object.entries(value)) {
        rows.push({ label: humanize(factor), value: describeRating(rating) })
      }
      continue
    }
    rows.push({ label: LABELS[key] ?? humanize(key), value: describeValue(key, value, names) })
  }
  return rows
}
