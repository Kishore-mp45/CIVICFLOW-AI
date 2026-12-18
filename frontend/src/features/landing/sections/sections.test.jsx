import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { CategoryGlyph } from '../illustrations/CategoryGlyph'
import { StylizedMap } from '../illustrations/StylizedMap'

import { HeroFilm } from './HeroFilm'
import { LandingHeader } from './LandingHeader'

const renderWithRouter = (ui) => render(<MemoryRouter>{ui}</MemoryRouter>)

function setReducedMotion(matches) {
  window.matchMedia = () => ({
    matches,
    addEventListener: () => {},
    removeEventListener: () => {},
  })
}

/** Stands in for a CSS animation, so the real browser API is not needed. */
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

afterEach(() => {
  delete Element.prototype.getAnimations
  delete window.matchMedia
  vi.unstubAllGlobals()
})

describe('HeroFilm', () => {
  it('reads as one headline, with the supporting line and both ways in', () => {
    renderWithRouter(<HeroFilm />)

    expect(
      screen.getByRole('heading', {
        level: 1,
        name: 'A complaint isn’t resolved until the problem is genuinely fixed.',
      }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'CivicFlow brings intelligence, transparency and accountability to civic issue resolution.',
      ),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Report a problem' })).toHaveAttribute(
      'href',
      '/citizen/new',
    )
    expect(screen.getByRole('link', { name: 'Track my complaint' })).toHaveAttribute(
      'href',
      '/citizen',
    )
  })

  it('labels the illustration as a concept and describes the film in words', () => {
    renderWithRouter(<HeroFilm />)

    expect(screen.getByText('Concept Preview')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /municipal building above a city map/i })).toBeVisible()
    expect(screen.getByRole('figure')).toHaveAccessibleDescription(/illustrative concept/i)
    expect(screen.getByText('From complaint to verified resolution.')).toBeInTheDocument()
  })

  it('makes clear that a person, not the AI, decides', () => {
    renderWithRouter(<HeroFilm />)
    const panel = screen.getByRole('heading', { name: 'AI verification' }).closest('section')

    expect(within(panel).getByText('Staff review required')).toBeInTheDocument()
    expect(
      within(panel).getByText('AI prepares the assessment. A person makes the decision.'),
    ).toBeInTheDocument()
  })

  it('plays as a film the visitor can pause and scrub', () => {
    const animations = [fakeAnimation(2000), fakeAnimation(10600)]
    Element.prototype.getAnimations = () => animations
    vi.stubGlobal('requestAnimationFrame', (callback) => setTimeout(() => callback(0), 16))
    vi.stubGlobal('cancelAnimationFrame', (id) => clearTimeout(id))

    renderWithRouter(<HeroFilm />)
    const hero = screen.getByRole('region', { name: /genuinely fixed/i })
    expect(hero).toHaveAttribute('data-cf-timeline', 'playing')

    fireEvent.click(screen.getByRole('button', { name: 'Pause animation' }))
    expect(hero).toHaveAttribute('data-cf-timeline', 'paused')

    fireEvent.change(screen.getByRole('slider', { name: 'Animation progress' }), {
      target: { value: '500' },
    })
    expect(animations.map((a) => a.currentTime)).toEqual([5300, 5300])

    fireEvent.click(screen.getByRole('button', { name: 'Replay animation' }))
    expect(hero).toHaveAttribute('data-cf-timeline', 'playing')
    expect(animations.map((a) => a.currentTime)).toEqual([0, 0])
  })

  it('shows the finished frame without controls when motion is reduced', () => {
    Element.prototype.getAnimations = () => [fakeAnimation(10600)]
    setReducedMotion(true)

    renderWithRouter(<HeroFilm />)

    expect(screen.getByRole('region', { name: /genuinely fixed/i })).toHaveAttribute(
      'data-cf-timeline',
      'ended',
    )
    expect(screen.queryByRole('group', { name: 'Animation controls' })).not.toBeInTheDocument()
  })

  it('falls back to the finished frame where animations cannot be driven', () => {
    renderWithRouter(<HeroFilm />)

    expect(screen.getByRole('region', { name: /genuinely fixed/i })).toHaveAttribute(
      'data-cf-timeline',
      'unsupported',
    )
    expect(screen.queryByRole('group', { name: 'Animation controls' })).not.toBeInTheDocument()
    // Everything is still there to read and use.
    expect(screen.getByRole('link', { name: 'Report a problem' })).toBeInTheDocument()
  })
})

describe('LandingHeader', () => {
  class MockObserver {
    static last = null
    constructor(callback) {
      this.callback = callback
      MockObserver.last = this
    }
    observe() {}
    disconnect() {}
  }

  beforeEach(() => {
    MockObserver.last = null
  })

  it('offers sign in and registration', () => {
    renderWithRouter(<LandingHeader />)
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login')
    expect(screen.getByRole('link', { name: 'Create account' })).toHaveAttribute(
      'href',
      '/register',
    )
  })

  it('turns dark once the page scrolls, and back at the top', () => {
    vi.stubGlobal('IntersectionObserver', MockObserver)
    renderWithRouter(<LandingHeader />)
    const header = screen.getByRole('banner')
    expect(header).toHaveAttribute('data-scrolled', 'false')

    act(() => MockObserver.last.callback([{ isIntersecting: false }]))
    expect(header).toHaveAttribute('data-scrolled', 'true')
    expect(header).toHaveClass('cf-dark')

    act(() => MockObserver.last.callback([{ isIntersecting: true }]))
    expect(header).toHaveAttribute('data-scrolled', 'false')
    expect(header).not.toHaveClass('cf-dark')
  })

  it('stays light when the browser cannot watch scrolling', () => {
    renderWithRouter(<LandingHeader />)
    expect(screen.getByRole('banner')).toHaveAttribute('data-scrolled', 'false')
  })
})

describe('map illustration', () => {
  it('gives each category its own shape', () => {
    const shapes = ['pothole', 'garbage', 'drainage', 'streetlight', 'water'].map((category) => {
      const { container } = render(
        <svg>
          <CategoryGlyph category={category} />
        </svg>,
      )
      const glyph = container.querySelector('.cf-glyph')
      return `${glyph.tagName}:${glyph.getAttribute('points') ?? ''}`
    })
    expect(new Set(shapes).size).toBe(5)
  })

  it('draws a link only between markers that exist', () => {
    const { container } = render(
      <svg>
        <StylizedMap
          streets="M0 0 H10"
          markers={[
            { id: 'a', category: 'pothole', x: 0, y: 0 },
            { id: 'b', category: 'pothole', x: 50, y: 50 },
          ]}
          links={[
            ['a', 'b'],
            ['a', 'missing'],
          ]}
        />
      </svg>,
    )
    expect(container.querySelectorAll('.cf-link')).toHaveLength(1)
    expect(container.querySelectorAll('.cf-glyph')).toHaveLength(2)
  })
})
