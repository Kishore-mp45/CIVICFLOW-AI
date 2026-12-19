import { render, renderHook, screen } from '@testing-library/react'
import { useRef } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useTimeline } from '@/components/motion/useTimeline'

import { AssessmentPanel } from './AssessmentPanel'
import { ConceptBadge } from './ConceptBadge'
import { ConnectorPath } from './ConnectorPath'
import { ReviewIndicator } from './ReviewIndicator'
import { SectionHeading } from './SectionHeading'
import { useReplayOnView } from './useReplayOnView'

describe('useTimeline on a landing film', () => {
  // A stand-in for a CSS animation, so the real browser API is not needed.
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

  let animations

  function Film() {
    const rootRef = useRef(null)
    const timeline = useTimeline(rootRef)
    return (
      <div ref={rootRef} data-testid="film">
        <span>{timeline.status}</span>
      </div>
    )
  }

  beforeEach(() => {
    animations = [fakeAnimation(1000), fakeAnimation(4000)]
    Element.prototype.getAnimations = () => animations
    vi.stubGlobal('requestAnimationFrame', (callback) => setTimeout(() => callback(0), 16))
    vi.stubGlobal('cancelAnimationFrame', (id) => clearTimeout(id))
  })

  afterEach(() => {
    delete Element.prototype.getAnimations
    delete window.matchMedia
    vi.unstubAllGlobals()
  })

  it('plays by itself, with no buttons or slider to operate', () => {
    render(<Film />)

    expect(screen.getByTestId('film')).toHaveAttribute('data-cf-timeline', 'playing')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
    expect(screen.queryByRole('slider')).not.toBeInTheDocument()
  })

  it('rests on the final frame, with no controls, under reduced motion', () => {
    window.matchMedia = () => ({
      matches: true,
      addEventListener: () => {},
      removeEventListener: () => {},
    })
    render(<Film />)

    expect(screen.getByTestId('film')).toHaveAttribute('data-cf-timeline', 'ended')
    expect(animations.map((a) => a.currentTime)).toEqual([4000, 4000])
  })

  it('falls back to the finished frame when the browser cannot drive animations', () => {
    delete Element.prototype.getAnimations
    render(<Film />)

    expect(screen.getByTestId('film')).toHaveAttribute('data-cf-timeline', 'unsupported')
  })
})

describe('useReplayOnView', () => {
  const setup = (inView, overrides = {}) => {
    const timeline = { status: 'ended', reduced: false, replay: vi.fn(), ...overrides }
    const hook = renderHook(({ visible }) => useReplayOnView(visible, timeline), {
      initialProps: { visible: inView },
    })
    return { timeline, ...hook }
  }

  it('plays a finished film again when it scrolls back into view', () => {
    const { timeline, rerender } = setup(false)
    rerender({ visible: true })
    expect(timeline.replay).toHaveBeenCalledTimes(1)
  })

  it('does not loop a film that ends while it is still in view', () => {
    const { timeline } = setup(true)
    expect(timeline.replay).not.toHaveBeenCalled()
  })

  it('leaves a film that is still playing alone', () => {
    const { timeline, rerender } = setup(false, { status: 'playing' })
    rerender({ visible: true })
    expect(timeline.replay).not.toHaveBeenCalled()
  })

  it('does nothing under reduced motion', () => {
    const { timeline, rerender } = setup(false, { reduced: true })
    rerender({ visible: true })
    expect(timeline.replay).not.toHaveBeenCalled()
  })
})

describe('landing parts', () => {
  it('ConceptBadge labels a visual as a concept and explains it to screen readers', () => {
    render(<ConceptBadge />)
    expect(screen.getByText('Concept Preview')).toBeInTheDocument()
    expect(screen.getByText(/Illustrative demonstration, not live data/)).toBeInTheDocument()
  })

  it('ReviewIndicator writes the state out in words', () => {
    const { rerender } = render(<ReviewIndicator />)
    expect(screen.getByText('Staff review required')).toBeInTheDocument()

    rerender(<ReviewIndicator status="done" />)
    expect(screen.getByText('Reviewed by staff')).toBeInTheDocument()

    rerender(<ReviewIndicator status="pending">Waiting for an officer</ReviewIndicator>)
    expect(screen.getByText('Waiting for an officer')).toBeInTheDocument()
  })

  it('AssessmentPanel lists each check with its state spelled out', () => {
    render(
      <AssessmentPanel
        title="AI verification"
        badge={<ConceptBadge />}
        footer="AI gives an assessment. A person confirms."
        rows={[
          { label: 'Visual comparison', value: 'Consistent', state: 'ok', meter: 0.8 },
          { label: 'Evidence consistency', value: 'Check photo date', state: 'attention' },
          { label: 'Review', value: 'Not yet', state: 'pending' },
        ]}
      />,
    )

    expect(screen.getByRole('heading', { name: 'AI verification' })).toBeInTheDocument()
    expect(screen.getByText('Concept Preview')).toBeInTheDocument()
    expect(screen.getByText('Consistent')).toBeInTheDocument()
    expect(screen.getByText(': Passed')).toBeInTheDocument()
    expect(screen.getByText(': Needs attention')).toBeInTheDocument()
    expect(screen.getByText(': Pending')).toBeInTheDocument()
    expect(screen.getByText('AI gives an assessment. A person confirms.')).toBeInTheDocument()
    expect(screen.getAllByRole('listitem')).toHaveLength(3)
  })

  it('AssessmentPanel staggers row delays only when animated', () => {
    const rows = [
      { label: 'One', value: 'a', state: 'ok' },
      { label: 'Two', value: 'b', state: 'ok' },
    ]
    const { rerender } = render(
      <AssessmentPanel title="Checks" rows={rows} animated delay={1000} stagger={250} />,
    )
    const items = screen.getAllByRole('listitem')
    expect(items[0].style.getPropertyValue('--cf-s')).toBe('1000ms')
    expect(items[1].style.getPropertyValue('--cf-s')).toBe('1250ms')

    rerender(<AssessmentPanel title="Checks" rows={rows} />)
    expect(screen.getAllByRole('listitem')[0].style.getPropertyValue('--cf-s')).toBe('')
  })

  it('SectionHeading renders the chosen heading level, eyebrow and lead', () => {
    render(
      <SectionHeading as="h3" eyebrow="How it works" title="Five agents">
        Each one has a single job.
      </SectionHeading>,
    )
    expect(screen.getByRole('heading', { level: 3, name: 'Five agents' })).toBeInTheDocument()
    expect(screen.getByText('How it works')).toBeInTheDocument()
    expect(screen.getByText('Each one has a single job.')).toBeInTheDocument()
  })

  it('ConnectorPath draws any path using a normalised length', () => {
    const { container } = render(
      <svg>
        <ConnectorPath d="M0 0 L10 10" delay={400} duration={700} />
      </svg>,
    )
    const path = container.querySelector('path')
    expect(path).toHaveAttribute('pathLength', '1')
    expect(path).toHaveAttribute('aria-hidden', 'true')
    expect(path.style.getPropertyValue('--cf-s')).toBe('400ms')
    expect(path.style.getPropertyValue('--cf-d')).toBe('700ms')
  })
})
