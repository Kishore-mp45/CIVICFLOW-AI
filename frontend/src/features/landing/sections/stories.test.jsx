import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import LandingPage from '../LandingPage'

import { CityMapDemo } from './CityMapDemo'
import { PrinciplesBand } from './PrinciplesBand'
import { ProofOfFix } from './ProofOfFix'
import { RecurrenceStory } from './RecurrenceStory'
import { WorkflowStory } from './WorkflowStory'

const renderWithRouter = (ui) => render(<MemoryRouter>{ui}</MemoryRouter>)

function setReducedMotion(matches) {
  window.matchMedia = () => ({
    matches,
    addEventListener: () => {},
    removeEventListener: () => {},
  })
}

const fakeAnimation = (endTime) => ({
  animationName: 'cf-rise',
  effect: { getComputedTiming: () => ({ endTime }), target: null },
  currentTime: 0,
  playState: 'running',
  pause() {
    this.playState = 'paused'
  },
  play() {
    this.playState = 'running'
  },
})

function stubAnimations(endTime = 6000) {
  Element.prototype.getAnimations = () => [fakeAnimation(endTime)]
  vi.stubGlobal('requestAnimationFrame', (callback) => setTimeout(() => callback(0), 16))
  vi.stubGlobal('cancelAnimationFrame', (id) => clearTimeout(id))
}

afterEach(() => {
  delete Element.prototype.getAnimations
  delete window.matchMedia
  vi.unstubAllGlobals()
})

describe('WorkflowStory', () => {
  it('shows exactly the five agents, in order, as one set of tabs', () => {
    render(<WorkflowStory />)
    const tabs = within(screen.getByRole('tablist', { name: 'The five agents' })).getAllByRole(
      'tab',
    )
    expect(tabs.map((tab) => tab.querySelector('.cf-path__name').textContent)).toEqual([
      'Complaint Agent',
      'Verification Agent',
      'Prioritization Agent',
      'Department Agent',
      'Resolution Agent',
    ])
    expect(tabs[0]).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel')).toHaveAccessibleName(/complaint agent/i)
  })

  it('shows what the chosen agent does and the rule that keeps it in check', () => {
    render(<WorkflowStory />)
    fireEvent.click(screen.getByRole('tab', { name: /prioritization agent/i }))

    const panel = screen.getByRole('tabpanel')
    expect(within(panel).getByRole('heading', { name: 'Prioritization Agent' })).toBeVisible()
    expect(within(panel).getByText(/never sets the final score/i)).toBeInTheDocument()
    expect(within(panel).getByText('Step 3 of 5')).toBeInTheDocument()
  })

  it('moves between agents with the arrow keys, Home and End', () => {
    render(<WorkflowStory />)
    const tabs = screen.getAllByRole('tab')

    fireEvent.keyDown(tabs[0], { key: 'ArrowRight' })
    expect(tabs[1]).toHaveAttribute('aria-selected', 'true')
    expect(tabs[1]).toHaveFocus()
    expect(tabs[1]).toHaveAttribute('tabindex', '0')
    expect(tabs[0]).toHaveAttribute('tabindex', '-1')

    fireEvent.keyDown(tabs[1], { key: 'End' })
    expect(tabs[4]).toHaveFocus()
    fireEvent.keyDown(tabs[4], { key: 'ArrowRight' })
    expect(tabs[0]).toHaveFocus()
    fireEvent.keyDown(tabs[0], { key: 'ArrowUp' })
    expect(tabs[4]).toHaveFocus()
    fireEvent.keyDown(tabs[4], { key: 'Home' })
    expect(tabs[0]).toHaveAttribute('aria-selected', 'true')
  })

  it('says that people review what the agents are unsure about', () => {
    render(<WorkflowStory />)
    expect(screen.getByText(/stop for staff review at any step/i)).toBeInTheDocument()
  })
})

describe('ProofOfFix', () => {
  it('presents the AI view as an assessment, with a person deciding', () => {
    render(<ProofOfFix />)

    expect(screen.getByText('AI assessment, not a guarantee.')).toBeInTheDocument()
    expect(
      screen.getByText('A member of staff decides whether the repair is accepted.'),
    ).toBeInTheDocument()
    expect(document.querySelector('.cf-review')).toHaveTextContent('Awaiting staff review')
    expect(screen.getAllByText('Concept Preview')).toHaveLength(2)
    expect(screen.getByText(/photo comparison shown here is a concept/i)).toBeInTheDocument()
  })

  it('lets the visitor move the divide between before and after', () => {
    render(<ProofOfFix />)
    const slider = screen.getByRole('slider', { name: 'Before and after comparison' })
    expect(slider).toHaveValue('50')
    expect(slider).toHaveAttribute('aria-valuetext', '50% before, 50% after repair')

    fireEvent.change(slider, { target: { value: '20' } })
    expect(slider).toHaveAttribute('aria-valuetext', '20% before, 80% after repair')
    expect(slider.closest('figure')).toHaveStyle({ '--cf-split': '20%' })
    expect(slider.closest('figure')).toHaveAttribute('data-cf-auto', 'false')
  })
})

describe('RecurrenceStory', () => {
  it('tells the story in text as well as pictures', () => {
    render(<RecurrenceStory />)

    expect(
      screen.getByRole('heading', {
        level: 2,
        name: 'Fixed once. Returned again. Detected by CivicFlow.',
      }),
    ).toBeInTheDocument()
    const events = within(screen.getByRole('list', { name: /timeline/i })).getAllByRole('listitem')
    expect(events.map((event) => event.textContent)).toEqual([
      expect.stringContaining('Pothole reported'),
      expect.stringContaining('Marked as repaired'),
      expect.stringContaining('Reported again'),
    ])
    expect(screen.getByRole('heading', { name: 'Recurrence detected' })).toBeInTheDocument()
    expect(screen.getByText('Concept Preview')).toBeInTheDocument()
  })

  it('plays by itself once it is on screen, with no player controls', () => {
    stubAnimations()
    render(<RecurrenceStory />)

    const section = screen.getByRole('region', { name: /fixed once/i })
    expect(section).toHaveAttribute('data-cf-timeline', 'playing')
    expect(screen.queryByRole('button', { name: /pause|play|replay/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('slider')).not.toBeInTheDocument()
  })

  it('rests on the finished frame when motion is reduced', () => {
    stubAnimations()
    setReducedMotion(true)
    render(<RecurrenceStory />)

    expect(screen.getByRole('region', { name: /fixed once/i })).toHaveAttribute(
      'data-cf-timeline',
      'ended',
    )
    expect(screen.queryByRole('group', { name: /controls/i })).not.toBeInTheDocument()
  })
})

describe('CityMapDemo', () => {
  const mapMarkers = () =>
    screen.getByRole('img', { name: /illustrated city map/i }).querySelectorAll('.cf-glyph')

  it('lists every category with its demonstration count', () => {
    render(<CityMapDemo />)
    const chips = within(screen.getByRole('group', { name: 'Show categories' })).getAllByRole(
      'button',
    )
    expect(chips).toHaveLength(5)
    chips.forEach((chip) => expect(chip).toHaveAttribute('aria-pressed', 'true'))
    // 4 single pothole markers and a cluster of 6.
    expect(screen.getByRole('button', { name: /pothole/i })).toHaveAccessibleName(
      'Pothole 10 reports',
    )
    expect(screen.getByText('Concept Preview')).toBeInTheDocument()
  })

  it('hides and shows a category from the legend', () => {
    render(<CityMapDemo />)
    const before = mapMarkers().length
    const pothole = screen.getByRole('button', { name: /pothole/i })

    fireEvent.click(pothole)
    expect(pothole).toHaveAttribute('aria-pressed', 'false')
    expect(mapMarkers()).toHaveLength(before - 4)

    fireEvent.click(pothole)
    expect(mapMarkers()).toHaveLength(before)
  })
})

describe('PrinciplesBand', () => {
  it('keeps the capabilities anchor and states the design facts', () => {
    render(<PrinciplesBand />)
    expect(screen.getByRole('region', { name: /ai does the paperwork/i })).toHaveAttribute(
      'id',
      'capabilities',
    )
    expect(screen.getAllByRole('heading', { level: 3 })).toHaveLength(6)
    // Screen readers get each final value, whatever the count-up is showing.
    const values = [...document.querySelectorAll('.cf-fact')].map((fact) => [
      fact.querySelector('dt').textContent,
      fact.querySelector('dd .sr-only').textContent,
    ])
    expect(values).toEqual([
      ['specialist AI agents', '5'],
      ['spoken languages', '5'],
      ['roles with separate access', '4'],
      ['of status changes recorded', '100%'],
    ])
  })

  it('counts in whole numbers, with the final width reserved so nothing shifts', () => {
    setReducedMotion(false)
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date', 'performance'] })
    vi.stubGlobal('requestAnimationFrame', (callback) =>
      setTimeout(() => callback(performance.now()), 16),
    )
    vi.stubGlobal('cancelAnimationFrame', (id) => clearTimeout(id))
    // Every fact is on screen at once.
    vi.stubGlobal(
      'IntersectionObserver',
      class {
        constructor(callback) {
          this.callback = callback
        }
        observe() {
          this.callback([{ isIntersecting: true }])
        }
        disconnect() {}
      },
    )
    try {
      render(<PrinciplesBand />)
      act(() => {
        vi.advanceTimersByTime(300)
      })
      const last = [...document.querySelectorAll('.cf-fact__digits')].at(-1)
      const [reserve, live] = last.children
      expect(reserve).toHaveTextContent('100')
      expect(live.textContent).toMatch(/^\d+$/)
      expect(Number(live.textContent)).toBeGreaterThan(0)
      expect(Number(live.textContent)).toBeLessThan(100)
      act(() => {
        vi.advanceTimersByTime(1500)
      })
      expect(live).toHaveTextContent(/^100$/)
    } finally {
      vi.useRealTimers()
    }
  })
})

describe('LandingPage', () => {
  it('reads as one outline, with the nav anchors in place', () => {
    renderWithRouter(<LandingPage />)

    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(screen.getAllByRole('heading', { level: 2 }).map((h) => h.textContent)).toEqual([
      'Tell us in whatever way is easiest',
      'Five agents. One accountable path. A person wherever it matters.',
      'Closed is not the same as fixed.',
      'Fixed once. Returned again. Detected by CivicFlow.',
      'Every report has a place. Patterns become visible.',
      'AI does the paperwork. People make the calls.',
      'Something broken on your street?',
    ])
    expect(document.getElementById('how')).not.toBeNull()
    expect(document.getElementById('capabilities')).not.toBeNull()
    expect(screen.getByRole('link', { name: 'Get started' })).toHaveAttribute('href', '/register')
    expect(screen.getByRole('contentinfo')).toHaveTextContent(/emergency services/i)
  })

  it('shows no player controls on either film', () => {
    stubAnimations()
    renderWithRouter(<LandingPage />)

    expect(screen.queryByRole('group', { name: /animation controls/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /pause|play|replay/i })).not.toBeInTheDocument()
    expect(screen.queryByRole('slider', { name: /animation progress/i })).not.toBeInTheDocument()
  })
})
