import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as workflowApi from '@/api/workflow'

import AgentPipelinePage from './AgentPipelinePage'
import { AgentPipelineStepper } from './AgentPipelineStepper'

vi.mock('@/api/workflow', async (original) => ({
  ...(await original()),
  listWorkflowRuns: vi.fn(),
  getComplaintWorkflowTrace: vi.fn(),
}))

function stage(agent, next, extra = {}) {
  return {
    agent,
    status: 'completed',
    model: 'groq:test',
    duration_ms: 1840,
    output: { confidence: 0.9 },
    created_at: '2026-12-18T09:10:00Z',
    activity: {
      read: [{ label: 'Citizen’s text', text: `Read by ${agent}`, file_id: null }],
      checked: [{ label: 'Similar complaints nearby', result: '2 open and 0 closed within 50 m.' }],
      decided: { result: `Decision of ${agent}`, reason: `Reason of ${agent}` },
      next: { action: 'continue', reasons: [], detail: null, ...next },
    },
    ...extra,
  }
}

const step = (name) => screen.getByRole('heading', { level: 3, name }).closest('li')

describe('AgentPipelineStepper', () => {
  it('shows what each agent read, checked and decided, and where the complaint went', () => {
    render(
      <AgentPipelineStepper
        defaultOpen
        stages={[
          stage('complaint'),
          stage('verification', {
            action: 'review',
            reasons: ['location_problem', 'possible_duplicate'],
            detail: 'The point is outside every known area.',
          }),
          stage('prioritization', {
            action: 'request_info',
            reasons: ['missing_details'],
            detail: 'How large is it?',
          }),
          stage('resolution', { action: 'create_work_order' }),
        ]}
      />,
    )

    const complaint = within(step('Complaint Agent'))
    expect(complaint.getAllByRole('term').map((term) => term.textContent)).toEqual([
      'Read',
      'Checked',
      'Decided',
      'Next',
    ])
    expect(complaint.getByText('Read by complaint')).toBeVisible()
    expect(complaint.getByText('2 open and 0 closed within 50 m.')).toBeVisible()
    expect(complaint.getByText('Decision of complaint')).toBeVisible()
    expect(complaint.getByText('Reason of complaint')).toBeVisible()
    expect(complaint.getByText('Continued to the Verification Agent.')).toBeVisible()

    const verification = within(step('Verification Agent'))
    expect(
      verification.getByText('Sent to staff for review: Check the location, Possible duplicate.'),
    ).toBeVisible()
    expect(verification.getByText('The point is outside every known area.')).toBeVisible()

    const prioritization = within(step('Prioritization Agent'))
    expect(prioritization.getByText('Paused to ask the citizen a question.')).toBeVisible()
    expect(prioritization.getByText('How large is it?')).toBeVisible()

    expect(
      within(step('Resolution Agent')).getByText('Went on to create the work order.'),
    ).toBeVisible()
    expect(within(step('Department Agent')).getByText('Not run')).toBeVisible()
  })

  it('opens and closes one agent, or all of them', async () => {
    const user = userEvent.setup()
    render(<AgentPipelineStepper stages={[stage('complaint'), stage('verification')]} />)
    expect(screen.getByText('Read by complaint')).not.toBeVisible()
    expect(step('Complaint Agent')).toHaveTextContent('Decided: Decision of complaint')

    const toggle = screen.getByRole('button', { name: 'What this agent did (Complaint Agent)' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByText('Read by complaint')).toBeVisible()
    expect(screen.getByText('Read by verification')).not.toBeVisible()

    await user.click(screen.getByRole('button', { name: 'Show all steps' }))
    expect(screen.getByText('Read by verification')).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Hide all steps' }))
    expect(screen.getByText('Read by complaint')).not.toBeVisible()
  })

  it('shortens a long text until asked for all of it', async () => {
    const user = userEvent.setup()
    const letter = `${'The drain is blocked. '.repeat(20)}Last words.`
    const long = stage('complaint')
    long.activity.read = [{ label: 'Document 1', text: letter, file_id: 4 }]
    render(<AgentPipelineStepper defaultOpen stages={[long]} />)
    expect(screen.queryByText(/Last words/)).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Show more' }))
    expect(screen.getByText(/Last words/)).toBeVisible()
  })

  it('shows the answer of an agent that ran before steps were recorded, and says why', () => {
    render(
      <AgentPipelineStepper
        defaultOpen
        stages={[
          stage('complaint', null, {
            activity: null,
            output: { category_name: 'pothole', summary: 'Deep pothole' },
          }),
        ]}
      />,
    )
    expect(screen.getByText(/ran before steps were recorded/)).toBeVisible()
    expect(screen.getByText('Deep pothole')).toBeVisible()
    expect(screen.queryByRole('button', { name: /What this agent did/ })).toBeNull()
  })
})

describe('AgentPipelinePage', () => {
  beforeEach(() => {
    workflowApi.listWorkflowRuns.mockResolvedValue([
      { id: 1, complaint_id: 5, complaint_reference: 'CF-000005', complaint_status: 'ASSIGNED' },
    ])
    workflowApi.getComplaintWorkflowTrace.mockResolvedValue({
      complaint_id: 5,
      complaint_reference: 'CF-000005',
      complaint_status: 'ASSIGNED',
      run_status: 'completed',
      review_reasons: ['pilot_approval'],
      stages: [stage('complaint')],
    })
  })

  it('opens with the steps showing, and has no simulated run', async () => {
    render(
      <MemoryRouter initialEntries={['/staff/pipeline']}>
        <AgentPipelinePage />
      </MemoryRouter>,
    )
    expect(await screen.findByText('Read by complaint')).toBeVisible()
    expect(screen.getByText('Pilot approval')).toBeVisible()
    expect(screen.queryByText(/simulat|preview/i)).toBeNull()
  })
})
