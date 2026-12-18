/*
 * The AI control visualisation: the LangGraph pipeline drawn as connected stations.
 *
 * The stations are the real pipeline (CLAUDE.md, "The five agents"): multimodal input, the five
 * agents in order, the policy RAG service the Department agent consults, and the human review
 * checkpoint (a LangGraph interrupt). RAG and HITL are shared services, not extra agents.
 *
 * Live mode takes a workflow trace from the API; demo mode plays a run on a loop.
 */
import { motion, useReducedMotion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'

import { cn } from '@/lib/utils'

import { COLORS, POLICY, STATIONS, STATUS_TEXT, stationStatuses } from './stations'

/** A looping demonstration run: one station at a time, pausing at the human checkpoint. */
function demoStatuses(tick) {
  const order = STATIONS.map((s) => s.id)
  const steps = order.length + 2 // two extra ticks: approval, then a pause with everything done
  const t = tick % (steps + 1)
  const out = {}
  order.forEach((id, i) => {
    if (i < t) out[id] = 'completed'
    else if (i === t) out[id] = id === 'hitl' ? 'waiting' : 'running'
    else out[id] = 'pending'
  })
  if (t === order.length) out.hitl = 'waiting'
  out.policy =
    out.department === 'running'
      ? 'running'
      : out.department === 'completed'
        ? 'completed'
        : 'pending'
  return out
}

/** Vertical layout when the diagram's own box is too narrow for one readable row. */
function useVertical(ref) {
  const [vertical, setVertical] = useState(false)
  useEffect(() => {
    const node = ref.current
    if (!node || typeof ResizeObserver === 'undefined') return undefined
    const observer = new ResizeObserver(([entry]) => setVertical(entry.contentRect.width < 620))
    observer.observe(node)
    return () => observer.disconnect()
  }, [ref])
  return vertical
}

function layout(vertical) {
  if (vertical) {
    const pos = Object.fromEntries(STATIONS.map((s, i) => [s.id, [110, 70 + i * 128]]))
    pos.policy = [370, pos.department[1] + 40]
    return { w: 430, h: 70 + STATIONS.length * 128, pos, arc: false }
  }
  const pos = Object.fromEntries(STATIONS.map((s, i) => [s.id, [86 + i * 158, 150]]))
  pos.policy = [pos.department[0], 296]
  return { w: 1120, h: 380, pos, arc: true }
}

function Packet({ from, to, color, delay = 0 }) {
  const reduce = useReducedMotion()
  if (reduce) return null
  return (
    <motion.circle
      r="5"
      fill={color}
      initial={{ cx: from[0], cy: from[1], opacity: 0 }}
      animate={{ cx: [from[0], to[0]], cy: [from[1], to[1]], opacity: [0, 1, 1, 0] }}
      transition={{
        duration: 1.3,
        repeat: Infinity,
        ease: 'easeInOut',
        delay,
        times: [0, 0.15, 0.85, 1],
      }}
      style={{ filter: `drop-shadow(0 0 6px ${color})` }}
    />
  )
}

function edgeEnds(a, b, ra, rb) {
  const dx = b[0] - a[0]
  const dy = b[1] - a[1]
  const len = Math.hypot(dx, dy) || 1
  return [
    [a[0] + (dx / len) * ra, a[1] + (dy / len) * ra],
    [b[0] - (dx / len) * rb, b[1] - (dy / len) * rb],
  ]
}

function Station({ station, at, status, vertical }) {
  const color = COLORS[status]
  const Icon = station.icon
  const r = station.kind === 'service' ? 27 : 33
  const [x, y] = at
  const side = vertical && station.id !== 'policy'
  const labelX = side ? x + r + 14 : x
  const labelY = side ? y - 4 : y + r + 22
  const anchor = side ? 'start' : 'middle'
  const human = station.kind === 'human'
  return (
    <g aria-label={`${station.title}, ${station.role}: ${STATUS_TEXT[status]}`} role="listitem">
      {status === 'running' || status === 'waiting' ? (
        <circle cx={x} cy={y} r={r + 12} fill={color} opacity="0.12" className="cf-pulse" />
      ) : null}
      {human ? (
        <rect
          x={x - r}
          y={y - r}
          width={r * 2}
          height={r * 2}
          rx="18"
          fill="#ffffff"
          stroke={color}
          strokeWidth={status === 'pending' ? 1.5 : 2.5}
          filter="url(#an-shadow)"
        />
      ) : (
        <circle
          cx={x}
          cy={y}
          r={r}
          fill="#ffffff"
          stroke={color}
          strokeWidth={status === 'pending' ? 1.5 : 2.5}
          strokeDasharray={station.kind === 'service' ? '4 4' : undefined}
          filter="url(#an-shadow)"
        />
      )}
      {status === 'running' ? (
        <circle
          cx={x}
          cy={y}
          r={r + 6}
          fill="none"
          stroke={color}
          strokeWidth="2"
          strokeDasharray="10 14"
          strokeLinecap="round"
          className="cf-spin"
        />
      ) : null}
      <Icon
        x={x - 12}
        y={y - 12}
        width={24}
        height={24}
        color={status === 'pending' ? '#8a97a8' : color}
        strokeWidth={1.8}
        aria-hidden="true"
      />
      {status === 'completed' ? (
        <g transform={`translate(${x + r * 0.72} ${y - r * 0.72})`}>
          <circle r="9" fill={COLORS.completed} stroke="#fff" strokeWidth="2" />
          <path
            d="M-3.6 0.2 l2.4 2.5 l4.8 -5"
            fill="none"
            stroke="#fff"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>
      ) : null}
      <text
        x={labelX}
        y={labelY}
        textAnchor={anchor}
        fontSize="15"
        fontWeight="650"
        fill="#13233a"
        fontFamily="var(--font-sans)"
      >
        {station.title}
      </text>
      <text
        x={labelX}
        y={labelY + 18}
        textAnchor={anchor}
        fontSize="13"
        fill="#5b6b80"
        fontFamily="var(--font-sans)"
      >
        {status === 'waiting' ? 'Awaiting approval' : station.role}
      </text>
    </g>
  )
}

/**
 * @param trace  { stages, runStatus, complaintStatus } for live mode; omit for the demo loop
 * @param animatedStep  1-5 while the pipeline page plays a simulated preview
 */
export function AgentNetwork({
  trace = null,
  animatedStep = null,
  demo = false,
  className,
  title = 'LangGraph agent pipeline',
}) {
  const figureRef = useRef(null)
  const vertical = useVertical(figureRef)
  const [tick, setTick] = useState(0)
  const reduce = useReducedMotion()

  useEffect(() => {
    if (!demo || reduce) return undefined
    const timer = setInterval(() => setTick((t) => t + 1), 1400)
    return () => clearInterval(timer)
  }, [demo, reduce])

  let statuses = demo
    ? demoStatuses(reduce ? STATIONS.length + 1 : tick)
    : stationStatuses(trace ?? {})
  if (!demo && typeof animatedStep === 'number') {
    // The simulated preview: agents before the current step are done, the current one works.
    const agents = STATIONS.filter((s) => s.kind === 'agent')
    statuses = { ...statuses, input: 'completed', hitl: 'pending' }
    agents.forEach((a, i) => {
      const n = i + 1
      statuses[a.id] = n < animatedStep ? 'completed' : n === animatedStep ? 'running' : 'pending'
    })
    statuses.policy = statuses.department === 'running' ? 'running' : statuses.department
  }

  const { w, h, pos, arc } = layout(vertical)
  const edges = STATIONS.slice(0, -1).map((s, i) => [s, STATIONS[i + 1]])

  return (
    <figure ref={figureRef} className={cn('w-full', className)}>
      <svg
        viewBox={`0 0 ${w} ${h}`}
        className={cn('block h-auto w-full', vertical && 'mx-auto max-w-[420px]')}
        role="list"
        aria-label={title}
      >
        <defs>
          <filter id="an-shadow" x="-40%" y="-40%" width="180%" height="180%">
            <feDropShadow dx="0" dy="6" stdDeviation="7" floodColor="#1c3554" floodOpacity="0.12" />
          </filter>
        </defs>

        {arc ? (
          <g aria-hidden="true">
            {/* Conditional edge: doubts, hazards or low confidence go straight to a person */}
            <path
              d={`M${pos.verification[0]} ${pos.verification[1] - 42} C ${pos.verification[0] + 60} 40, ${pos.hitl[0] - 80} 40, ${pos.hitl[0]} ${pos.hitl[1] - 42}`}
              fill="none"
              stroke="#e3b456"
              strokeWidth="1.6"
              strokeDasharray="5 6"
              className={statuses.hitl === 'waiting' ? 'cf-flow' : undefined}
            />
            <text
              x={(pos.verification[0] + pos.hitl[0]) / 2}
              y="40"
              textAnchor="middle"
              fontSize="11.5"
              fill="#8a5a00"
              fontFamily="var(--font-sans)"
            >
              conditional route: doubt, hazard or low confidence → a person decides
            </text>
          </g>
        ) : null}

        <g aria-hidden="true">
          {edges.map(([a, b]) => {
            const [p1, p2] = edgeEnds(pos[a.id], pos[b.id], 40, 40)
            const lit = statuses[a.id] === 'completed'
            const flowing = lit && ['running', 'waiting'].includes(statuses[b.id])
            const done = lit && statuses[b.id] === 'completed'
            return (
              <g key={a.id}>
                <line
                  x1={p1[0]}
                  y1={p1[1]}
                  x2={p2[0]}
                  y2={p2[1]}
                  stroke={done ? '#9fd6b6' : flowing ? '#9cc0f2' : '#e1e7ef'}
                  strokeWidth={flowing ? 4 : 3}
                  strokeLinecap="round"
                />
                {flowing ? (
                  <>
                    <Packet
                      from={p1}
                      to={p2}
                      color={statuses[b.id] === 'waiting' ? COLORS.waiting : COLORS.running}
                    />
                    <Packet
                      from={p1}
                      to={p2}
                      color={statuses[b.id] === 'waiting' ? COLORS.waiting : COLORS.running}
                      delay={0.65}
                    />
                  </>
                ) : null}
              </g>
            )
          })}
          {(() => {
            const [p1, p2] = edgeEnds(pos.department, pos.policy, 40, 34)
            const active = statuses.policy === 'running'
            return (
              <g>
                <line
                  x1={p1[0]}
                  y1={p1[1]}
                  x2={p2[0]}
                  y2={p2[1]}
                  stroke={
                    active ? '#86c9c2' : statuses.policy === 'completed' ? '#9fd6b6' : '#e1e7ef'
                  }
                  strokeWidth="2.5"
                  strokeDasharray="4 5"
                />
                {active ? (
                  <>
                    <Packet from={p1} to={p2} color="#14928a" />
                    <Packet from={p2} to={p1} color="#14928a" delay={0.65} />
                  </>
                ) : null}
              </g>
            )
          })()}
        </g>

        <Station station={POLICY} at={pos.policy} status={statuses.policy} vertical={vertical} />
        {STATIONS.map((station) => (
          <Station
            key={station.id}
            station={station}
            at={pos[station.id]}
            status={statuses[station.id]}
            vertical={vertical}
          />
        ))}
      </svg>
      <figcaption className="mt-3 flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-sm text-muted-foreground">
        <span className="flex items-center gap-2">
          <span aria-hidden="true" className="h-1 w-6 rounded bg-[#9cc0f2]" />
          Sequential edge
        </span>
        <span className="flex items-center gap-2">
          <span
            aria-hidden="true"
            className="h-0.5 w-6 bg-[repeating-linear-gradient(90deg,#14928a_0_4px,transparent_4px_8px)]"
          />
          Tool call to policy search
        </span>
        {arc ? (
          <span className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className="h-0.5 w-6 bg-[repeating-linear-gradient(90deg,#e3b456_0_4px,transparent_4px_9px)]"
            />
            Conditional route to a person
          </span>
        ) : null}
        <span>
          Every step writes to one shared state, checkpointed in PostgreSQL, so a run can pause for
          a person and resume.
        </span>
      </figcaption>
    </figure>
  )
}
