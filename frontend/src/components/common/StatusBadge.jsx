import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { describeStatus } from '@/utils/status'

// Full class names are written out so Tailwind can find them.
const TONE_CLASSES = {
  neutral: 'bg-tone-neutral text-tone-neutral-foreground',
  info: 'bg-tone-info text-tone-info-foreground',
  progress: 'bg-tone-progress text-tone-progress-foreground',
  warning: 'bg-tone-warning text-tone-warning-foreground',
  success: 'bg-tone-success text-tone-success-foreground',
  danger: 'bg-tone-danger text-tone-danger-foreground',
}

export function StatusBadge({ status, className }) {
  const { label, tone } = describeStatus(status)
  return <Badge className={cn(TONE_CLASSES[tone], className)}>{label}</Badge>
}
