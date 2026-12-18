import { canObserve, useInView } from '@/components/motion/useInView'
import { useReducedMotion } from '@/components/motion/useReducedMotion'

/**
 * Holds the entrance animations inside it (the `cf-in-*` classes) until it scrolls into view, so
 * they play when they can be seen rather than on page load. Unlike `Reveal`, which moves one
 * block, this starts a whole choreographed sequence.
 *
 * Nothing is held when the browser cannot watch scrolling or motion is reduced. The pause itself
 * lives in `landing.css` (`data-cf-play`).
 */
export function PlayInView({ as: Tag = 'div', threshold = 0.25, children, ...rest }) {
  const reduced = useReducedMotion()
  const [ref, inView] = useInView({ threshold })
  const waiting = !reduced && canObserve() && !inView

  return (
    <Tag ref={ref} data-cf-play={waiting ? 'waiting' : 'running'} {...rest}>
      {children}
    </Tag>
  )
}
