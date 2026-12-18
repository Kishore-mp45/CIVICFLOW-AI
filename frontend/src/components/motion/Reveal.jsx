import { canObserve, useInView } from './useInView'
import { useReducedMotion } from './useReducedMotion'

/**
 * Fades and lifts its content in when it scrolls into view.
 *
 * The finished state is the normal state. Content is held back only when the browser can watch
 * scrolling and the visitor has not asked for reduced motion, so nothing is ever left hidden.
 * The look of each state lives in `landing.css` (`data-cf-reveal`).
 */
export function Reveal({ as: Tag = 'div', delay = 0, className, style, children, ...rest }) {
  const reduced = useReducedMotion()
  const [ref, inView] = useInView()
  const held = !reduced && canObserve() && !inView

  return (
    <Tag
      ref={ref}
      data-cf-reveal={held ? 'pending' : 'shown'}
      className={className}
      style={delay ? { ...style, '--cf-delay': `${delay}ms` } : style}
      {...rest}
    >
      {children}
    </Tag>
  )
}
