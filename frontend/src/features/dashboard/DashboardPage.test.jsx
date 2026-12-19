import { fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { getDashboardAnalytics } from '@/api/analytics'

import DashboardPage from './DashboardPage'

vi.mock('@/api/analytics', () => ({ getDashboardAnalytics: vi.fn() }))

// Shaped like DashboardAnalyticsOut (backend/app/schemas/analytics.py). The lists are
// deliberately out of order: the page must sort them itself.
const SAMPLE = {
  total_complaints: 1234,
  open_backlog: 40,
  by_status: [
    { status: 'RESOLVED', count: 600 },
    { status: 'SUBMITTED', count: 400 },
    { status: 'IN_PROGRESS', count: 234 },
  ],
  by_category: [
    { category_id: 2, category_name: 'Garbage', count: 300 },
    { category_id: 1, category_name: 'Pothole', count: 900 },
  ],
  by_priority: [
    { priority_level: 'low', count: 500 },
    { priority_level: 'critical', count: 34 },
    { priority_level: 'high', count: 700 },
  ],
  by_department: [
    // Larger than any department, to check that "Unassigned" still goes last.
    { department_id: null, department_name: 'Unassigned', count: 900 },
    { department_id: 3, department_name: 'Roads', count: 800 },
  ],
  daily_counts: [
    { date: '2026-12-01', count: 5 },
    { date: '2026-12-02', count: 7 },
  ],
  median_assignment_hours: 3.25,
  median_resolution_hours: null,
  ai_oversight: {
    total_runs: 50,
    review_rate: 0.3,
    override_count: 4,
    override_rate: 0.08,
    overrides_by_agent: [
      { agent: 'department', count: 3, rate: 0.06 },
      { agent: 'complaint', count: 1, rate: 0.02 },
    ],
    returned_work_orders: 2,
  },
}

function renderAt(path = '/staff/dashboard') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <DashboardPage />
    </MemoryRouter>,
  )
}

const itemsOf = (listName) =>
  within(screen.getByRole('list', { name: listName }))
    .getAllByRole('listitem')
    .map((item) => item.textContent.replace(/\s+/g, ' ').trim())

beforeEach(() => {
  vi.mocked(getDashboardAnalytics).mockReset()
})

describe('DashboardPage', () => {
  it('shows the headline figures as real values', async () => {
    getDashboardAnalytics.mockResolvedValue(SAMPLE)
    renderAt()

    const kpis = await screen.findByRole('region', { name: 'Key performance indicators' })
    // The count-up's final value is always in the page for screen readers.
    expect(within(kpis).getAllByText('1,234').length).toBeGreaterThan(0)
    expect(within(kpis).getAllByText('40').length).toBeGreaterThan(0)
    expect(within(kpis).getByText('3.3 hrs')).toBeInTheDocument()
    expect(within(kpis).getByText('No data')).toBeInTheDocument()
  })

  it('lists statuses in lifecycle order with their share of the total', async () => {
    getDashboardAnalytics.mockResolvedValue(SAMPLE)
    renderAt()

    await screen.findByRole('list', { name: 'Complaints by status' })
    expect(itemsOf('Complaints by status')).toEqual([
      'Submitted 400 (32%)',
      'In progress 234 (19%)',
      'Resolved 600 (49%)',
    ])
  })

  it('ranks categories and departments, and orders priorities from P0', async () => {
    getDashboardAnalytics.mockResolvedValue(SAMPLE)
    renderAt()

    await screen.findByRole('list', { name: 'Complaints by category' })
    expect(itemsOf('Complaints by category')).toEqual(['Pothole 900 (73%)', 'Garbage 300 (24%)'])
    expect(itemsOf('Complaints by department')).toEqual(['Roads 800 (65%)', 'Unassigned 900 (73%)'])
    expect(itemsOf('Complaints by priority')).toEqual([
      'P0 · Critical priority 34 (3%)',
      'P1 · High priority 700 (57%)',
      'P3 · Low priority 500 (41%)',
    ])
  })

  it('draws every distribution bar as its share of all complaints', async () => {
    getDashboardAnalytics.mockResolvedValue({
      ...SAMPLE,
      total_complaints: 10,
      by_status: [{ status: 'SUBMITTED', count: 5 }],
      by_category: [{ category_id: 1, category_name: 'Pothole', count: 2 }],
      by_department: [{ department_id: 3, department_name: 'Roads', count: 1 }],
      by_priority: [
        { priority_level: 'high', count: 6 },
        { priority_level: 'unassigned', count: 4 },
      ],
    })
    renderAt()

    await screen.findByRole('list', { name: 'Complaints by priority' })
    // The largest row is not stretched to a full bar: 6 of 10 is 60%.
    const fills = (listName) =>
      within(screen.getByRole('list', { name: listName }))
        .getAllByRole('listitem')
        .map((item) => item.querySelector('.dash-meter__bar').style.getPropertyValue('--dash-fill'))
    expect(fills('Complaints by status')).toEqual(['0.5'])
    expect(fills('Complaints by category')).toEqual(['0.2'])
    expect(fills('Complaints by department')).toEqual(['0.1'])
    expect(fills('Complaints by priority')).toEqual(['0.6', '0.4'])
    expect(itemsOf('Complaints by priority')).toEqual([
      'P1 · High priority 6 (60%)',
      'No priority set 4 (40%)',
    ])
  })

  it('names the agents and keeps them in the order they run', async () => {
    getDashboardAnalytics.mockResolvedValue(SAMPLE)
    renderAt()

    await screen.findByRole('list', { name: 'Staff overrides by agent' })
    expect(itemsOf('Staff overrides by agent')).toEqual([
      'Complaint Agent 1 (2.0%)',
      'Department Agent 3 (6.0%)',
    ])
    expect(screen.getByText('30.0%')).toBeInTheDocument()
  })

  it('shows the AI oversight figures as they are, without counting up', async () => {
    getDashboardAnalytics.mockResolvedValue(SAMPLE)
    renderAt()

    const oversight = await screen.findByRole('region', { name: /ai oversight/i })
    // Below the fold a count-up would sit at 0 until seen, so these are plain text.
    expect(within(oversight).getByText('50')).not.toHaveAttribute('aria-hidden')
    expect(within(oversight).getByText('2')).toBeInTheDocument()
    expect(within(oversight).getByText('8.0%')).toBeInTheDocument()
  })

  it('offers the data behind a list as a table on request', async () => {
    getDashboardAnalytics.mockResolvedValue(SAMPLE)
    renderAt()

    const card = (await screen.findByText('Status breakdown')).closest('[data-slot="card"]')
    expect(within(card).queryByRole('table')).not.toBeInTheDocument()
    fireEvent.click(within(card).getByRole('button', { name: 'Show data table' }))
    expect(within(card).getByRole('table')).toBeInTheDocument()
    // The drawn trend chart is hidden from screen readers, so its table is always present.
    const trend = screen.getByText('Daily complaint trend').closest('[data-slot="card"]')
    expect(within(trend).getByRole('table', { hidden: true })).toBeInTheDocument()
  })

  it('links to the complaint map of the same portal', async () => {
    getDashboardAnalytics.mockResolvedValue(SAMPLE)
    renderAt('/officer/dashboard')

    expect(await screen.findByRole('link', { name: 'Open complaint map' })).toHaveAttribute(
      'href',
      '/officer/map',
    )
  })

  it('keeps the last figures on screen while a refresh loads', async () => {
    getDashboardAnalytics.mockResolvedValueOnce(SAMPLE).mockReturnValueOnce(new Promise(() => {}))
    renderAt()
    const kpis = await screen.findByRole('region', { name: 'Key performance indicators' })

    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }))

    expect(kpis).toBeInTheDocument()
    expect(kpis.closest('.dash-results')).toHaveAttribute('aria-busy', 'true')
    expect(screen.queryByText('Loading dashboard metrics')).not.toBeInTheDocument()
  })

  it('reports a failed load and lets the user retry', async () => {
    getDashboardAnalytics.mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(SAMPLE)
    renderAt()

    expect(await screen.findByText('Operations dashboard could not be loaded')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /try again|retry/i }))
    expect(await screen.findByRole('region', { name: 'Key performance indicators' })).toBeVisible()
  })

  it('says so when the range holds no complaints', async () => {
    getDashboardAnalytics.mockResolvedValue({
      ...SAMPLE,
      total_complaints: 0,
      by_status: [],
      by_category: [],
      by_priority: [],
      by_department: [],
      daily_counts: [],
    })
    renderAt()

    expect(await screen.findByText('No complaints in this range')).toBeInTheDocument()
  })
})
