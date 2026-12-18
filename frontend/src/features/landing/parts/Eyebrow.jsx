import { cn } from '@/lib/utils'

/** A small uppercase label above a heading. */
export function Eyebrow({ className, children, ...rest }) {
  return (
    <p className={cn('cf-eyebrow', className)} {...rest}>
      {children}
    </p>
  )
}
