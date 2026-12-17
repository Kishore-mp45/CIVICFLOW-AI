import { cn } from '@/lib/utils'
import { describeNotification } from '@/utils/notifications'
import { TONE_CLASSES } from '@/utils/tones'

/** The round category icon. The category name is also written next to it, never colour alone. */
export function NotificationIcon({ eventType, className }) {
  const { icon: Icon, tone } = describeNotification({ event_type: eventType })
  return (
    <span
      aria-hidden="true"
      className={cn(
        'flex size-9 shrink-0 items-center justify-center rounded-full',
        TONE_CLASSES[tone],
        className,
      )}
    >
      <Icon className="size-4.5" />
    </span>
  )
}
