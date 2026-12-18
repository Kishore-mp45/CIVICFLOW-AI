import { cn } from '@/lib/utils'

import { Eyebrow } from './Eyebrow'

/**
 * Eyebrow, serif heading and an optional lead paragraph. Put the quieter part of a headline in
 * `<span className="cf-muted">`. `as` picks the heading level so the page outline stays correct.
 */
export function SectionHeading({
  id,
  eyebrow,
  title,
  as: Heading = 'h2',
  align = 'left',
  className,
  children,
}) {
  return (
    <div className={cn('cf-heading', align === 'center' && 'cf-heading--center', className)}>
      {eyebrow ? <Eyebrow>{eyebrow}</Eyebrow> : null}
      <Heading id={id} className="cf-h2">
        {title}
      </Heading>
      {children ? <p className="cf-lead">{children}</p> : null}
    </div>
  )
}
