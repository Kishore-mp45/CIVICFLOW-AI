import { useCountUp } from '@/components/motion/useCountUp'
import { Card, CardContent, CardDescription, CardHeader } from '@/components/ui/card'
import { cn } from '@/lib/utils'

/**
 * A whole number that counts up when the page loads (not when scrolled to, so it is right
 * within a second wherever it sits). Screen readers get the final value.
 */
function CountedNumber({ value }) {
  const [ref, shown] = useCountUp(value, { duration: 900, startOn: 'mount' })
  return (
    <>
      <span ref={ref} aria-hidden="true">
        {Math.round(shown).toLocaleString('en-IN')}
      </span>
      <span className="sr-only">{value.toLocaleString('en-IN')}</span>
    </>
  )
}

/**
 * One headline figure: a label, the value, an optional helper line and an optional meter for a
 * rate measured against 100%.
 *
 * With `countUp`, a whole number counts up when the page loads and is exact within a second.
 * It is kept for the headline KPIs; figures further down are shown plainly. Formatted values
 * (hours, percentages, "No data") are always shown as they are.
 *
 * `variant="card"` is a standalone card (the KPI row); `variant="inset"` sits inside another card.
 */
export function StatTile({
  title,
  value,
  helper,
  icon: Icon,
  meter,
  countUp = false,
  variant = 'card',
  className,
}) {
  const counted = countUp && typeof value === 'number' && Number.isInteger(value)
  const shown = typeof value === 'number' ? value.toLocaleString('en-IN') : value
  const figure = (
    <p className="dash-stat__value">{counted ? <CountedNumber value={value} /> : shown}</p>
  )
  const meterBar =
    typeof meter === 'number' ? (
      <span className="dash-meter__track dash-stat__meter" aria-hidden="true">
        <span
          className="dash-meter__bar"
          style={{ '--dash-fill': Math.min(1, Math.max(0, meter)) }}
        />
      </span>
    ) : null

  if (variant === 'inset') {
    return (
      <div className={cn('dash-stat dash-stat--inset', className)}>
        <p className="dash-stat__label">{title}</p>
        {figure}
        {meterBar}
        {helper ? <p className="dash-stat__helper">{helper}</p> : null}
      </div>
    )
  }

  return (
    <Card className={cn('dash-stat', className)}>
      <CardHeader className="pb-2">
        <div className="flex items-center justify-between gap-2">
          <CardDescription className="text-sm font-medium text-foreground">{title}</CardDescription>
          {Icon ? (
            <span className="rounded-lg bg-accent p-2 text-accent-foreground">
              <Icon aria-hidden="true" className="size-4" />
            </span>
          ) : null}
        </div>
      </CardHeader>
      <CardContent>
        {figure}
        {meterBar}
        {helper ? <p className="dash-stat__helper">{helper}</p> : null}
      </CardContent>
    </Card>
  )
}
