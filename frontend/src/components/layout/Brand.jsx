import { Link } from 'react-router-dom'

import { cn } from '@/lib/utils'

/** The mark is a route: a complaint travelling between two stations. */
export function BrandMark({ className }) {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn('size-8 shrink-0', className)}>
      <rect width="32" height="32" rx="16" className="fill-primary" />
      <path
        d="M9 23c0-7 14-7 14-14"
        fill="none"
        strokeWidth="3"
        strokeLinecap="round"
        className="stroke-primary-foreground"
      />
      <circle cx="9" cy="23" r="3.5" className="fill-primary-foreground" />
      <circle cx="23" cy="9" r="3.5" className="fill-primary-foreground" />
    </svg>
  )
}

export function Brand({ to = '/', className }) {
  return (
    <Link
      to={to}
      className={cn(
        'flex min-h-11 items-center gap-2.5 rounded-md font-heading text-xl font-semibold tracking-tight whitespace-nowrap',
        className,
      )}
    >
      <BrandMark />
      <span translate="no">CivicFlow AI</span>
    </Link>
  )
}
