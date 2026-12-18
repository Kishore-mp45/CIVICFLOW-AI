import { InfoIcon } from 'lucide-react'

import { cn } from '@/lib/utils'

/**
 * Marks a visual as an illustration or demonstration rather than verified live data. The note is
 * read out by screen readers so the meaning is not carried by the dashed outline alone.
 */
export function ConceptBadge({
  label = 'Concept Preview',
  note = 'Illustrative demonstration, not live data.',
  className,
}) {
  return (
    <span className={cn('cf-concept', className)}>
      <InfoIcon aria-hidden="true" className="size-3.5" />
      <span>{label}</span>
      <span className="sr-only">. {note}</span>
    </span>
  )
}
