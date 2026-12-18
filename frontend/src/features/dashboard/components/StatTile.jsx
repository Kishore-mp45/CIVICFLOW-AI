import { useCountUp } from '@/components/motion/useCountUp'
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

// The portal's figure styles: an open block under a top rule.
const STYLES = {
  headline: {
    box: 'border-t border-input/60 pt-3',
    label: 'text-sm font-medium',
    value: 'mt-2 font-heading text-5xl font-semibold tracking-tight tabular-nums',
    helper: 'mt-2 text-sm text-muted-foreground',
  },
  inset: {
    box: 'border-t pt-3',
    label: 'text-xs font-medium text-muted-foreground',
    value: 'mt-1 font-heading text-3xl font-bold tabular-nums',
    helper: 'mt-0.5 text-xs text-muted-foreground',
  },
}

/**
 * One figure: a label, the value, an optional helper line and an optional meter for a rate
 * measured against 100%.
 *
 * With `countUp`, a whole number counts up when the page loads and is exact within a second.
 * It is kept for the headline KPIs; figures further down are shown plainly. Formatted values
 * (hours, percentages, "No data") are always shown as they are.
 *
 * `variant="headline"` is the KPI row; `variant="inset"` is a smaller figure inside a card.
 */
export function StatTile({
  title,
  value,
  helper,
  meter,
  countUp = false,
  variant = 'headline',
  className,
}) {
  const style = STYLES[variant] ?? STYLES.headline
  const counted = countUp && typeof value === 'number' && Number.isInteger(value)
  const shown = typeof value === 'number' ? value.toLocaleString('en-IN') : value

  return (
    <div className={cn('dash-stat', style.box, className)}>
      <p className={style.label}>{title}</p>
      <p className={style.value}>{counted ? <CountedNumber value={value} /> : shown}</p>
      {typeof meter === 'number' ? (
        <span className="dash-meter__track dash-stat__meter" aria-hidden="true">
          <span
            className="dash-meter__bar"
            style={{ '--dash-fill': Math.min(1, Math.max(0, meter)) }}
          />
        </span>
      ) : null}
      {helper ? <p className={style.helper}>{helper}</p> : null}
    </div>
  )
}
