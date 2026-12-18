import { useId } from 'react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { useReducedMotion } from '@/components/motion/useReducedMotion'

// Dates arrive as YYYY-MM-DD. Read them as UTC so no time zone moves them a day.
const toDate = (value) => new Date(`${value}T00:00:00Z`)
const shortDate = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
})
const longDate = new Intl.DateTimeFormat('en-IN', {
  weekday: 'short',
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
})

function formatShortDate(value) {
  const date = toDate(value)
  return Number.isNaN(date.getTime()) ? String(value) : shortDate.format(date)
}

function formatLongDate(value) {
  const date = toDate(value)
  return Number.isNaN(date.getTime()) ? String(value) : longDate.format(date)
}

function TrendTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null
  const count = payload[0].value
  return (
    <div className="dash-tooltip">
      <p className="dash-tooltip__label">{formatLongDate(label)}</p>
      <p className="dash-tooltip__value">
        {count} {count === 1 ? 'complaint' : 'complaints'}
      </p>
    </div>
  )
}

/**
 * Complaints per day: one line with a light area beneath, a solid hairline grid and a hover
 * tooltip. Points are marked only when there are few enough to read. The data table beside it
 * (in the card) is the accessible version, so the chart itself is decorative.
 */
export function TrendChart({ rows }) {
  const reduced = useReducedMotion()
  const gradientId = `trend-fill-${useId().replace(/[^a-zA-Z0-9_-]/g, '')}`
  const marker = { r: 4, fill: 'var(--chart-1)', stroke: 'var(--card)', strokeWidth: 2 }

  return (
    <ResponsiveContainer width="100%" height="100%">
      <AreaChart data={rows} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="var(--chart-1)" stopOpacity={0.18} />
            <stop offset="100%" stopColor="var(--chart-1)" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke="var(--chart-grid)" />
        <XAxis
          dataKey="date"
          tickFormatter={formatShortDate}
          tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
          tickLine={false}
          axisLine={{ stroke: 'var(--chart-grid)' }}
          minTickGap={24}
        />
        <YAxis
          allowDecimals={false}
          tick={{ fontSize: 12, fill: 'var(--muted-foreground)' }}
          tickLine={false}
          axisLine={false}
          width={40}
        />
        <Tooltip
          content={<TrendTooltip />}
          cursor={{ stroke: 'var(--muted-foreground)', strokeWidth: 1 }}
        />
        <Area
          type="linear"
          dataKey="count"
          name="Complaints"
          stroke="var(--chart-1)"
          strokeWidth={2}
          fill={`url(#${gradientId})`}
          dot={rows.length <= 14 ? marker : false}
          activeDot={{ ...marker, r: 5 }}
          isAnimationActive={!reduced}
          animationDuration={700}
        />
      </AreaChart>
    </ResponsiveContainer>
  )
}
