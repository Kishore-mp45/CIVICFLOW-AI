import { cn } from '@/lib/utils'

/**
 * A list of named amounts, each with a bar on one shared baseline: easier to compare than a
 * column chart with tilted labels, and readable as plain text by screen readers.
 *
 * rows: [{ key, name, value, figure?, detail?, fraction? }]
 * - `name` may be a node (for example a status badge).
 * - `figure` is the number shown (defaults to `value`); `detail` is a quieter note beside it.
 * - Bars are scaled to the largest value, unless a row gives its own `fraction` (0 to 1), for
 *   rates measured against a whole.
 *
 * Bars use the portal's single chart colour; the name and the figure always carry the meaning.
 */
export function MeterList({ rows, label, className }) {
  const max = Math.max(0, ...rows.map((row) => Number(row.value) || 0))

  return (
    <ul aria-label={label} className={cn('dash-meters', className)}>
      {rows.map((row) => {
        const fraction =
          typeof row.fraction === 'number'
            ? row.fraction
            : max > 0
              ? (Number(row.value) || 0) / max
              : 0
        return (
          <li key={row.key} className="dash-meter">
            {/* Spaces as text nodes, so the item reads "Name 12 (30%)"; the grid ignores them. */}
            <span className="dash-meter__name">{row.name}</span>{' '}
            <span className="dash-meter__figure">
              {row.figure ?? row.value}
              {row.detail ? (
                <>
                  {' '}
                  <span className="dash-meter__detail">{row.detail}</span>
                </>
              ) : null}
            </span>
            <span className="dash-meter__track" aria-hidden="true">
              <span
                className="dash-meter__bar"
                style={{ '--dash-fill': Math.min(1, Math.max(0, fraction)) }}
              />
            </span>
          </li>
        )
      })}
    </ul>
  )
}
