import { cn } from '@/lib/utils'

/**
 * A line that draws itself. Use inside an `<svg>`. `pathLength="1"` lets the stroke animation
 * work for any path, whatever its real length. Decorative, so it is hidden from screen readers.
 */
export function ConnectorPath({ d, delay = 0, duration = 900, className, style, ...rest }) {
  return (
    <path
      d={d}
      pathLength="1"
      aria-hidden="true"
      className={cn('cf-connector cf-in-draw', className)}
      style={{ ...style, '--cf-s': `${delay}ms`, '--cf-d': `${duration}ms` }}
      {...rest}
    />
  )
}
