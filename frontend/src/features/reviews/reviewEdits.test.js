import { describe, expect, it } from 'vitest'

import { describeReviewEdits } from './reviewEdits'

const lookups = {
  categories: [{ id: 4, name: 'Streetlight' }],
  departments: [{ id: 2, name: 'Roads' }],
  complaints: [{ id: 9, reference: 'CF-000009' }],
}

describe('describeReviewEdits', () => {
  it('shows names and labels instead of IDs and field codes', () => {
    expect(
      describeReviewEdits(
        {
          category_id: 4,
          department_id: 2,
          priority_level: 'high',
          work_order_draft: { title: 'Fix the lamp', summary: 'Replace the bulb.' },
          factor_ratings: { people_affected: 'many' },
          site_inspection: true,
        },
        lookups,
      ),
    ).toEqual([
      { label: 'Category', value: 'Streetlight' },
      { label: 'Department', value: 'Roads' },
      { label: 'Priority', value: 'P1 · High priority' },
      { label: 'Work order title', value: 'Fix the lamp' },
      { label: 'Work order summary', value: 'Replace the bulb.' },
      { label: 'People affected', value: 'Many' },
      { label: 'Site inspection', value: 'Requested' },
    ])
  })

  it('covers manual assignment, duplicates and questions, and never shows a raw ID', () => {
    const rows = describeReviewEdits(
      {
        department_id: 99,
        work_order_title: 'Clear the drain',
        primary_complaint_id: 9,
        question: 'Which side of the road?',
      },
      lookups,
    )
    expect(rows).toEqual([
      { label: 'Department', value: 'A department that is no longer active' },
      { label: 'Work order title', value: 'Clear the drain' },
      { label: 'Original complaint', value: 'CF-000009' },
      { label: 'Question to the citizen', value: 'Which side of the road?' },
    ])
    expect(JSON.stringify(rows)).not.toMatch(/99/)
  })

  it('returns nothing when there were no changes', () => {
    expect(describeReviewEdits(null)).toEqual([])
    expect(describeReviewEdits({})).toEqual([])
  })
})
