import { useEffect, useRef, useState } from 'react'

import { canObserve, useInView } from './useInView'
import { useReducedMotion } from './useReducedMotion'

const easeOut = (t) => 1 - Math.pow(1 - t, 3)

/**
 * Counts from 0 up to `target`, then from there to any new target. Returns `[ref, value]`.
 *
 * - `startOn: 'view'` (default) starts once the element is on screen, for story pages. Until
 *   then the value is 0, so do not use it for figures that must be right when printed or
 *   captured while off screen.
 * - `startOn: 'mount'` starts straight away, so the value is the target within `duration`
 *   wherever the element is. Use it for working figures such as dashboard KPIs.
 *
 * With reduced motion `value` is the target straight away; so it is for 'view' without
 * IntersectionObserver.
 *
 * While counting, `value` is fractional: round it before showing it.
 */
export function useCountUp(target, { duration = 1200, startOn = 'view' } = {}) {
  const reduced = useReducedMotion()
  const [ref, inView] = useInView({ threshold: 0.4 })
  const onMount = startOn === 'mount'
  const animate = !reduced && (onMount || canObserve())
  const started = onMount || inView
  const [current, setCurrent] = useState(0)
  const currentRef = useRef(0)

  useEffect(() => {
    if (!animate || !started) return undefined
    const from = currentRef.current
    const startedAt = performance.now()
    let frame = 0
    const tick = (now) => {
      const progress = Math.min(1, (now - startedAt) / duration)
      const next = from + (target - from) * easeOut(progress)
      currentRef.current = next
      setCurrent(next)
      if (progress < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [animate, started, target, duration])

  return [ref, animate ? current : target]
}
