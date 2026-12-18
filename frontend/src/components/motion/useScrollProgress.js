import { useEffect, useRef } from 'react'

import { useReducedMotion } from './useReducedMotion'

const clamp01 = (value) => Math.min(1, Math.max(0, value))

/**
 * How far an element has travelled through the viewport, written straight to the element as the
 * CSS variable `--cf-progress` (0 to 1) so React does not re-render on every scroll.
 *
 * - `through`: 0 when the top edge enters at the bottom of the screen, 1 when the bottom edge
 *   leaves at the top.
 * - `pin`: for a tall element holding a sticky child; 0 at its top, 1 when its end reaches the
 *   bottom of the screen.
 *
 * The listener is passive and throttled to one update per frame. With reduced motion the
 * variable is simply set to 1, the finished state.
 */
export function useScrollProgress({ mode = 'through' } = {}) {
  const ref = useRef(null)
  const reduced = useReducedMotion()

  useEffect(() => {
    const element = ref.current
    if (!element) return undefined
    if (reduced) {
      element.style.setProperty('--cf-progress', '1')
      return undefined
    }

    let frame = 0
    const measure = () => {
      frame = 0
      const rect = element.getBoundingClientRect()
      const viewport = window.innerHeight || 1
      const progress =
        mode === 'pin'
          ? rect.height <= viewport
            ? 1
            : -rect.top / (rect.height - viewport)
          : (viewport - rect.top) / (rect.height + viewport)
      element.style.setProperty('--cf-progress', clamp01(progress).toFixed(4))
    }
    const schedule = () => {
      if (!frame) frame = requestAnimationFrame(measure)
    }

    measure()
    window.addEventListener('scroll', schedule, { passive: true })
    window.addEventListener('resize', schedule, { passive: true })
    return () => {
      window.removeEventListener('scroll', schedule)
      window.removeEventListener('resize', schedule)
      if (frame) cancelAnimationFrame(frame)
    }
  }, [mode, reduced])

  return ref
}
