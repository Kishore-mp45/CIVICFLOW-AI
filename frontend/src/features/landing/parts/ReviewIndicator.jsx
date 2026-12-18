import { CheckCircle2Icon, ClockIcon, UserCheckIcon } from 'lucide-react'

import { cn } from '@/lib/utils'

const STATES = {
  required: { Icon: UserCheckIcon, label: 'Staff review required' },
  pending: { Icon: ClockIcon, label: 'Awaiting staff review' },
  done: { Icon: CheckCircle2Icon, label: 'Reviewed by staff' },
}

/** Shows that a person, not the AI, makes the final call. The state is always written out. */
export function ReviewIndicator({ status = 'required', className, children }) {
  const { Icon, label } = STATES[status] ?? STATES.required
  return (
    <span className={cn('cf-review', className)} data-status={status}>
      <Icon aria-hidden="true" className="size-4" />
      <span>{children ?? label}</span>
    </span>
  )
}
