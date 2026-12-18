import { Link } from 'react-router-dom'

import { cn } from '@/lib/utils'

/**
 * The mark is a route: a complaint travelling between two stations.
 * `tone="dark"` is for use on the ink-green navigation panel.
 */
export function BrandMark({ className, tone = 'light' }) {
  const dark = tone === 'dark'
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" className={cn('size-8 shrink-0', className)}>
      <rect width="32" height="32" fill={dark ? '#f3ecdf' : '#1f3d33'} />
      <path
        d="M9 23c0-7 14-7 14-14"
        fill="none"
        strokeWidth="2.5"
        strokeLinecap="square"
        stroke={dark ? '#1f3d33' : '#f3ecdf'}
      />
      <circle cx="9" cy="23" r="3.5" fill={dark ? '#1f3d33' : '#f3ecdf'} />
      <circle cx="23" cy="9" r="3.5" fill={dark ? '#b23a18' : '#e9774f'} />
    </svg>
  )
}

export function Brand({ to = '/', className, tone = 'light' }) {
  return (
    <Link
      to={to}
      className={cn(
        'flex min-h-11 items-center gap-2.5 rounded-sm font-heading text-xl font-medium tracking-tight whitespace-nowrap',
        className,
      )}
    >
      <BrandMark tone={tone} />
      <span translate="no">
        CivicFlow{' '}
        <em className={cn('italic', tone === 'dark' ? 'text-[#f0b79f]' : 'text-primary')}>AI</em>
      </span>
    </Link>
  )
}
