import { Badge } from '@/components/ui/badge'
import { cn } from '@/lib/utils'
import { describeStatus } from '@/utils/status'
import { TONE_CLASSES } from '@/utils/tones'

export function StatusBadge({ status, className }) {
  const { label, tone } = describeStatus(status)
  return <Badge className={cn(TONE_CLASSES[tone], className)}>{label}</Badge>
}
