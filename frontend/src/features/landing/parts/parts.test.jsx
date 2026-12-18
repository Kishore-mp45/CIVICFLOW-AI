import { act, fireEvent, render, screen } from '@testing-library/react'
import { useRef } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useTimeline } from '@/components/motion/useTimeline'

import { AssessmentPanel } from './AssessmentPanel'
import { ConceptBadge } from './ConceptBadge'
import { ConnectorPath } from './ConnectorPath'
import { FilmControls } from './FilmControls'
import { ReviewIndicator } from './ReviewIndicator'
import { SectionHeading } from './SectionHeading'

function fakeTimeline(overrides = {}) {
  return {
    status: 'playing',
    duration: 11000,
    reduced: false,
    toggle: vi.fn(),
    replay: vi.fn(),
    pause: vi.fn(),
    play: vi.fn(),
    seek: vi.fn(),
    onFrame: vi.fn(() => () => {}),
    ...overrides,
  }
}

describe('FilmControls', () => {
  it('offers pause while playing, and play otherwise', () => {
    const { rerender } = render(<FilmControls timeline={fakeTimeline()} />)
    expect(screen.getByRole('button', { name: 'Pause animation' })).toBeInTheDocument()

    rerender(<FilmControls timeline={fakeTimeline({ status: 'paused' })} />)
    expect(screen.getByRole('button', { name: 'Play animation' })).toBeInTheDocument()
  })

  it('wires the play/pause and replay buttons', () => {
    const timeline = fakeTimeline()
    render(<FilmControls timeline={timeline} />)

    fireEvent.click(screen.getByRole('button', { name: 'Pause animation' }))
    fireEvent.click(screen.getByRole('button', { name: 'Replay animation' }))

    expect(timeline.toggle).toHaveBeenCalledTimes(1)
    expect(timeline.replay).toHaveBeenCalledTimes(1)
  })

  it('seeks to the matching moment when the scrubber moves', () => {
    const timeline = fakeTimeline()
    render(<FilmControls timeline={timeline} />)
    const scrubber = screen.getByRole('slider', { name: 'Animation progress' })

    fireEvent.change(scrubber, { target: { value: '500' } })
    expect(timeline.seek).toHaveBeenLastCalledWith(5500)

    fireEvent.change(scrubber, { target: { value: '0' } })
    expect(timeline.seek).toHaveBeenLastCalledWith(0)

    fireEvent.change(scrubber, { target: { value: '1000' } })
    expect(timeline.seek).toHaveBeenLastCalledWith(11000)
  })

  it('follows the film: the scrubber, its spoken value and the clock', () => {
    const timeline = fakeTimeline()
    render(<FilmControls timeline={timeline} />)
    const onFrame = timeline.onFrame.mock.calls[0][0]
    const scrubber = screen.getByRole('slider', { name: 'Animation progress' })

    act(() => onFrame({ time: 5500, duration: 11000 }))

    expect(scrubber.value).toBe('500')
    expect(scrubber).toHaveAttribute('aria-valuetext', '0:06 of 0:11')
    expect(scrubber.style.getPropertyValue('--cf-scrub')).toBe('50.00%')
    expect(screen.getByText('0:06 / 0:11')).toBeInTheDocument()
  })

  it('pauses while dragging and resumes afterwards if it was playing', () => {
    const timeline = fakeTimeline()
    const { rerender } = render(<FilmControls timeline={timeline} />)
    const scrubber = screen.getByRole('slider', { name: 'Animation progress' })

    fireEvent.pointerDown(scrubber)
    expect(timeline.pause).toHaveBeenCalledTimes(1)

    rerender(<FilmControls timeline={{ ...timeline, status: 'paused' }} />)
    fireEvent.pointerUp(scrubber)
    expect(timeline.play).toHaveBeenCalledTimes(1)
  })

  it('does not resume after a drag that was started while paused', () => {
    const timeline = fakeTimeline({ status: 'paused' })
    render(<FilmControls timeline={timeline} />)
    const scrubber = screen.getByRole('slider', { name: 'Animation progress' })

    fireEvent.pointerDown(scrubber)
    fireEvent.pointerUp(scrubber)

    expect(timeline.play).not.toHaveBeenCalled()
  })

  it('does not restart the film when a drag ends on the last frame', () => {
    const timeline = fakeTimeline()
    const { rerender } = render(<FilmControls timeline={timeline} />)
    const scrubber = screen.getByRole('slider', { name: 'Animation progress' })

    fireEvent.pointerDown(scrubber)
    rerender(<FilmControls timeline={{ ...timeline, status: 'ended' }} />)
    fireEvent.pointerUp(scrubber)

    expect(timeline.play).not.toHaveBeenCalled()
  })

  it.each([
    ['reduced motion', { reduced: true }],
    ['an unsupported browser', { status: 'unsupported' }],
    ['nothing to play', { duration: 0 }],
  ])('shows nothing for %s', (_label, overrides) => {
    render(<FilmControls timeline={fakeTimeline(overrides)} />)
    expect(screen.queryByRole('group', { name: 'Animation controls' })).not.toBeInTheDocument()
  })
})

describe('useTimeline with FilmControls', () => {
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
        <FilmControls timeline={timeline} />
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

  it('autoplays, then pauses and scrubs through the real controls', () => {
    render(<Film />)
    expect(screen.getByTestId('film')).toHaveAttribute('data-cf-timeline', 'playing')

    fireEvent.click(screen.getByRole('button', { name: 'Pause animation' }))
    expect(screen.getByTestId('film')).toHaveAttribute('data-cf-timeline', 'paused')
    expect(screen.getByRole('button', { name: 'Play animation' })).toBeInTheDocument()

    fireEvent.change(screen.getByRole('slider', { name: 'Animation progress' }), {
      target: { value: '250' },
    })
    expect(animations.map((a) => a.currentTime)).toEqual([1000, 1000])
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
    expect(screen.queryByRole('group', { name: 'Animation controls' })).not.toBeInTheDocument()
  })

  it('falls back to the finished frame when the browser cannot drive animations', () => {
    delete Element.prototype.getAnimations
    render(<Film />)

    expect(screen.getByTestId('film')).toHaveAttribute('data-cf-timeline', 'unsupported')
    expect(screen.queryByRole('group', { name: 'Animation controls' })).not.toBeInTheDocument()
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
