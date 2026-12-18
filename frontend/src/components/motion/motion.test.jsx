import { act, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { Reveal } from './Reveal'
import { useCountUp } from './useCountUp'
import { useInView } from './useInView'
import { useReducedMotion } from './useReducedMotion'
import { useScrollProgress } from './useScrollProgress'

/** A controllable IntersectionObserver. */
class MockObserver {
  static instances = []
  constructor(callback) {
    this.callback = callback
    MockObserver.instances.push(this)
  }
  observe() {}
  disconnect() {}
  trigger(isIntersecting) {
    this.callback([{ isIntersecting }])
  }
}

function setReducedMotion(matches) {
  Object.defineProperty(window, 'matchMedia', {
    configurable: true,
    writable: true,
    value: () => ({
      matches,
      addEventListener: () => {},
      removeEventListener: () => {},
    }),
  })
}

beforeEach(() => {
  MockObserver.instances = []
})

afterEach(() => {
  delete window.matchMedia
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  vi.useRealTimers()
})

describe('useReducedMotion', () => {
  function Probe() {
    return <p>{useReducedMotion() ? 'reduced' : 'full'}</p>
  }

  it('is false when the browser cannot report the setting', () => {
    render(<Probe />)
    expect(screen.getByText('full')).toBeInTheDocument()
  })

  it('follows the visitor’s setting', () => {
    setReducedMotion(true)
    render(<Probe />)
    expect(screen.getByText('reduced')).toBeInTheDocument()
  })
})

describe('useInView', () => {
  function Probe() {
    const [ref, inView] = useInView()
    return <p ref={ref}>{inView ? 'visible' : 'waiting'}</p>
  }

  it('counts as visible straight away when IntersectionObserver is missing', () => {
    render(<Probe />)
    expect(screen.getByText('visible')).toBeInTheDocument()
  })

  it('turns visible once the element scrolls into view', () => {
    vi.stubGlobal('IntersectionObserver', MockObserver)
    render(<Probe />)
    expect(screen.getByText('waiting')).toBeInTheDocument()

    act(() => MockObserver.instances[0].trigger(true))
    expect(screen.getByText('visible')).toBeInTheDocument()
  })
})

describe('Reveal', () => {
  it('shows its content when the browser cannot watch scrolling', () => {
    render(<Reveal>Hello</Reveal>)
    expect(screen.getByText('Hello')).toHaveAttribute('data-cf-reveal', 'shown')
  })

  it('holds its content back until it scrolls into view', () => {
    vi.stubGlobal('IntersectionObserver', MockObserver)
    render(
      <Reveal as="section" delay={120}>
        Hello
      </Reveal>,
    )
    const element = screen.getByText('Hello')
    expect(element.tagName).toBe('SECTION')
    expect(element).toHaveAttribute('data-cf-reveal', 'pending')
    expect(element.style.getPropertyValue('--cf-delay')).toBe('120ms')

    act(() => MockObserver.instances[0].trigger(true))
    expect(element).toHaveAttribute('data-cf-reveal', 'shown')
  })

  it('never hides content when the visitor asked for reduced motion', () => {
    vi.stubGlobal('IntersectionObserver', MockObserver)
    setReducedMotion(true)
    render(<Reveal>Hello</Reveal>)
    expect(screen.getByText('Hello')).toHaveAttribute('data-cf-reveal', 'shown')
  })
})

describe('useCountUp', () => {
  function Counter({ target }) {
    const [ref, value] = useCountUp(target, { duration: 1000 })
    return <p ref={ref}>{Math.round(value)}</p>
  }

  function useFakeClock() {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date', 'performance'] })
    vi.stubGlobal('requestAnimationFrame', (callback) =>
      setTimeout(() => callback(performance.now()), 16),
    )
    vi.stubGlobal('cancelAnimationFrame', (id) => clearTimeout(id))
  }

  it('shows the final number straight away without IntersectionObserver', () => {
    render(<Counter target={42} />)
    expect(screen.getByText('42')).toBeInTheDocument()
  })

  it('shows the final number straight away with reduced motion', () => {
    vi.stubGlobal('IntersectionObserver', MockObserver)
    setReducedMotion(true)
    render(<Counter target={42} />)
    expect(screen.getByText('42')).toBeInTheDocument()
  })

  it('waits at 0 until visible, then counts up to the target', () => {
    useFakeClock()
    vi.stubGlobal('IntersectionObserver', MockObserver)
    render(<Counter target={42} />)
    expect(screen.getByText('0')).toBeInTheDocument()

    act(() => MockObserver.instances[0].trigger(true))
    act(() => {
      vi.advanceTimersByTime(500)
    })
    const midway = Number(screen.getByText(/^\d+$/).textContent)
    expect(midway).toBeGreaterThan(0)
    expect(midway).toBeLessThan(42)

    act(() => {
      vi.advanceTimersByTime(1000)
    })
    expect(screen.getByText('42')).toBeInTheDocument()
  })

  it('with startOn "mount", reaches the target without ever being seen', () => {
    function MountCounter({ target }) {
      const [ref, value] = useCountUp(target, { duration: 1000, startOn: 'mount' })
      return <p ref={ref}>{Math.round(value)}</p>
    }
    useFakeClock()
    vi.stubGlobal('IntersectionObserver', MockObserver)
    const { rerender } = render(<MountCounter target={42} />)

    act(() => {
      vi.advanceTimersByTime(1100)
    })
    expect(screen.getByText('42')).toBeInTheDocument()

    // A new figure (after a refresh) counts on from the old one.
    rerender(<MountCounter target={50} />)
    act(() => {
      vi.advanceTimersByTime(300)
    })
    const midway = Number(screen.getByText(/^\d+$/).textContent)
    expect(midway).toBeGreaterThanOrEqual(42)
    expect(midway).toBeLessThan(50)
    act(() => {
      vi.advanceTimersByTime(1000)
    })
    expect(screen.getByText('50')).toBeInTheDocument()
  })
})

describe('useScrollProgress', () => {
  function Probe({ mode }) {
    const ref = useScrollProgress({ mode })
    return <div ref={ref} data-testid="probe" />
  }

  it('sets the finished state with reduced motion', () => {
    setReducedMotion(true)
    render(<Probe />)
    expect(screen.getByTestId('probe').style.getPropertyValue('--cf-progress')).toBe('1')
  })

  it('follows the element through the screen as the page scrolls', () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    vi.stubGlobal('requestAnimationFrame', (callback) => setTimeout(() => callback(0), 16))
    vi.stubGlobal('cancelAnimationFrame', (id) => clearTimeout(id))
    const rect = vi
      .spyOn(Element.prototype, 'getBoundingClientRect')
      .mockReturnValue({ top: 384, height: 768 })
    vi.spyOn(window, 'innerHeight', 'get').mockReturnValue(768)

    render(<Probe mode="through" />)
    const probe = screen.getByTestId('probe')
    expect(probe.style.getPropertyValue('--cf-progress')).toBe('0.2500')

    rect.mockReturnValue({ top: 0, height: 768 })
    act(() => {
      window.dispatchEvent(new Event('scroll'))
      vi.advanceTimersByTime(16)
    })
    expect(probe.style.getPropertyValue('--cf-progress')).toBe('0.5000')

    rect.mockReturnValue({ top: -768, height: 768 })
    act(() => {
      window.dispatchEvent(new Event('scroll'))
      vi.advanceTimersByTime(16)
    })
    expect(probe.style.getPropertyValue('--cf-progress')).toBe('1.0000')
  })

  it('in pin mode runs from 0 at the top to 1 when the end reaches the bottom', () => {
    vi.spyOn(window, 'innerHeight', 'get').mockReturnValue(800)
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue({
      top: -1000,
      height: 2600,
    })
    render(<Probe mode="pin" />)
    // 1000 scrolled of the 1800 it can travel.
    expect(screen.getByTestId('probe').style.getPropertyValue('--cf-progress')).toBe('0.5556')
  })
})
