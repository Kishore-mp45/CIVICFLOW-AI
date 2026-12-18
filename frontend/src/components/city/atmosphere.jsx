/*
 * The city's surroundings and life: the lake it sits in, building shadows, drifting clouds,
 * people on the pavements, boats, and the data links from the AI centre to each department.
 * Decorative only (aria-hidden); all motion stops when the user prefers reduced motion.
 */
import { motion, useReducedMotion } from 'framer-motion'
import { useMemo } from 'react'

import { BLOCK, BLOCKS, SIZE, blockCenter, iso, pts } from './iso'
import { Tree } from './primitives'

/* ---------- Lake, shore, islands and bridge ---------- */

const RIPPLES = [
  [-4.2, 2.5],
  [-3.1, 7.8],
  [-5.6, 11.4],
  [16.4, 1.8],
  [15.2, 6.6],
  [17.8, 9.9],
  [3.2, 16.1],
  [8.4, 15.4],
  [12.6, 17.2],
  [1.6, -3.4],
  [7.7, -4.1],
  [-1.5, 15.6],
  [18.5, 14.2],
  [-6.8, 5.2],
]

const ISLANDS = [
  {
    x: -6.4,
    y: 8.6,
    w: 2.6,
    d: 1.9,
    trees: [
      [-5.6, 9.2, 0.9, 0],
      [-4.7, 9.8, 0.7, 2],
    ],
  },
  {
    x: 15.4,
    y: 11.6,
    w: 2.1,
    d: 2.6,
    trees: [
      [16.2, 12.4, 1, 1],
      [16.6, 13.5, 0.75, 0],
    ],
  },
  {
    x: 4.6,
    y: -6.2,
    w: 3,
    d: 1.8,
    trees: [
      [5.4, -5.6, 0.8, 2],
      [6.6, -5.4, 0.95, 1],
    ],
  },
]

function Island({ x, y, w, d, trees }) {
  return (
    <g>
      <polygon
        points={pts([
          [x - 0.25, y - 0.25],
          [x + w + 0.25, y - 0.25],
          [x + w + 0.25, y + d + 0.25],
          [x - 0.25, y + d + 0.25],
        ])}
        fill="#cfe7e1"
        opacity="0.8"
      />
      <polygon
        points={pts([
          [x, y],
          [x + w, y],
          [x + w, y + d],
          [x, y + d],
        ])}
        fill="#dcefdc"
        stroke="#c6e1cb"
        strokeWidth="0.8"
      />
      {trees.map(([tx, ty, s, t]) => (
        <Tree key={`${tx}-${ty}`} x={tx} y={ty} size={s} tone={t} />
      ))}
    </g>
  )
}

function Bridge() {
  // From the middle road's right end out across the lake.
  const y = BLOCK * 2
  const x0 = SIZE + 0.9
  const x1 = SIZE + 9
  const r = 0.42
  const deck = pts([
    [x0, y - r, 2],
    [x1, y - r, 2],
    [x1, y + r, 2],
    [x0, y + r, 2],
  ])
  const side = pts([
    [x0, y + r, 2],
    [x1, y + r, 2],
    [x1, y + r, -4],
    [x0, y + r, -4],
  ])
  const piers = [x0 + 2, x0 + 4.5, x0 + 7]
  return (
    <g>
      {piers.map((px) => (
        <polygon
          key={px}
          points={pts([
            [px, y + r, -4],
            [px + 0.3, y + r, -4],
            [px + 0.3, y + r, -14],
            [px, y + r, -14],
          ])}
          fill="#c9d6e2"
        />
      ))}
      <polygon points={side} fill="#dfe7ef" stroke="#cbd6e2" strokeWidth="0.6" />
      <polygon points={deck} fill="#ffffff" stroke="#d7e0ea" strokeWidth="0.6" />
      {[x0 + 1, x0 + 3.2, x0 + 5.4, x0 + 7.6].map((px) => {
        const [lx, ly] = iso(px, y + r, 2)
        return (
          <g key={px}>
            <line x1={lx} y1={ly} x2={lx} y2={ly - 14} stroke="#b8c6d5" strokeWidth="1" />
            <circle cx={lx} cy={ly - 15} r="1.8" fill="#ffe7a3" />
          </g>
        )
      })}
    </g>
  )
}

/** Water around the city, wide enough to fill a full-screen view, plus a green shore. */
export function Surroundings() {
  const reduce = useReducedMotion()
  const far = 26
  const shore = 1.9
  return (
    <g aria-hidden="true">
      <polygon
        points={pts([
          [-far, -far, -10],
          [SIZE + far, -far, -10],
          [SIZE + far, SIZE + far, -10],
          [-far, SIZE + far, -10],
        ])}
        fill="url(#cf-water)"
      />
      {RIPPLES.map(([x, y], index) => {
        const [sx, sy] = iso(x, y, -10)
        return (
          <path
            key={`${x}-${y}`}
            d={`M${sx - 14} ${sy} q7 -3 14 0 t14 0`}
            fill="none"
            stroke="#ffffff"
            strokeWidth="1.4"
            strokeLinecap="round"
            className={reduce ? undefined : 'cf-ripple'}
            style={{ animationDelay: `${(index * 0.73) % 5}s` }}
            opacity="0.7"
          />
        )
      })}
      {ISLANDS.map((island) => (
        <Island key={`${island.x}-${island.y}`} {...island} />
      ))}
      <polygon
        points={pts([
          [-shore, -shore, -10],
          [SIZE + shore, -shore, -10],
          [SIZE + shore, SIZE + shore, -10],
          [-shore, SIZE + shore, -10],
        ])}
        fill="#e2efe6"
        stroke="#d1e6da"
        strokeWidth="1"
      />
      <Bridge />
      <Boats />
    </g>
  )
}

function Boat({ color }) {
  return (
    <g>
      <ellipse cx="0" cy="3" rx="16" ry="4" fill="#ffffff" opacity="0.5" />
      <path d="M-10 -2 L10 -2 L7 3 L-7 3 Z" fill="#ffffff" stroke="#b9c8d8" strokeWidth="0.7" />
      <rect x="-4" y="-7" width="7" height="5" rx="1" fill={color} />
    </g>
  )
}

function Boats() {
  const reduce = useReducedMotion()
  const trips = [
    { from: iso(-5, -1, -10), to: iso(-5, 13, -10), dur: 46, color: '#cfe3fb' },
    { from: iso(15.5, 15, -10), to: iso(1, 15.5, -10), dur: 58, color: '#d4f0ec' },
  ]
  return trips.map((trip, index) =>
    reduce ? (
      <g key={index} transform={`translate(${trip.from[0]} ${trip.from[1]})`}>
        <Boat color={trip.color} />
      </g>
    ) : (
      <motion.g
        key={index}
        initial={{ x: trip.from[0], y: trip.from[1] }}
        animate={{ x: [trip.from[0], trip.to[0]], y: [trip.from[1], trip.to[1]] }}
        transition={{ duration: trip.dur, repeat: Infinity, repeatType: 'reverse', ease: 'linear' }}
      >
        <Boat color={trip.color} />
      </motion.g>
    ),
  )
}

/* ---------- Shadows ---------- */

/**
 * A soft ground shadow for a building of the given height, cast away from a sun on the
 * upper left: the hull of the footprint and the footprint moved along the light direction.
 */
function shadowPoints(cx, cy, half, height) {
  const length = Math.min(3.2, height / 46)
  const a = length
  const b = -length * 0.35
  const x0 = cx - half
  const x1 = cx + half
  const y0 = cy - half
  const y1 = cy + half
  return pts([
    [x0, y0, 1.6],
    [x0 + a, y0 + b, 1.6],
    [x1 + a, y0 + b, 1.6],
    [x1 + a, y1 + b, 1.6],
    [x1, y1, 1.6],
    [x0, y1, 1.6],
  ])
}

export function Shadows({ sites, heights }) {
  return (
    <g aria-hidden="true" filter="url(#cf-blur)" opacity="0.5">
      {sites.map((site) => {
        const [cx, cy] = blockCenter(...site.slot)
        const height = heights[site.archetype] ?? 60
        const half = site.archetype === 'ai' ? 0.95 : site.archetype === 'hub' ? 0.8 : 1.15
        return <polygon key={site.id} points={shadowPoints(cx, cy, half, height)} fill="#8fa3ba" />
      })}
    </g>
  )
}

/* ---------- People on the pavements ---------- */

const PEOPLE_COLORS = ['#1f6fe0', '#0f7c74', '#e5484d', '#d18b0b', '#6e56cf', '#334155']

export function Walkers() {
  const reduce = useReducedMotion()
  const walkers = useMemo(() => {
    const list = []
    let n = 0
    for (let bx = 0; bx < BLOCKS; bx += 1) {
      for (let by = 0; by < BLOCKS; by += 1) {
        const x0 = bx * BLOCK + 0.62
        const x1 = (bx + 1) * BLOCK - 0.62
        const y0 = by * BLOCK + 0.62
        const y1 = (by + 1) * BLOCK - 0.62
        // One person along the front pavement and one along the right-hand pavement.
        list.push({ id: n, from: [x0, y1], to: [x1, y1], dur: 11 + (n % 5) * 2.4, delay: n * 0.9 })
        n += 1
        list.push({ id: n, from: [x1, y1], to: [x1, y0], dur: 12 + (n % 4) * 2.1, delay: n * 0.7 })
        n += 1
      }
    }
    return list
  }, [])
  if (reduce) return null
  return (
    <g aria-hidden="true">
      {walkers.map((w) => {
        const [x1, y1] = iso(w.from[0], w.from[1], 1.6)
        const [x2, y2] = iso(w.to[0], w.to[1], 1.6)
        const color = PEOPLE_COLORS[w.id % PEOPLE_COLORS.length]
        return (
          <motion.g
            key={w.id}
            initial={{ x: x1, y: y1 }}
            animate={{ x: [x1, x2], y: [y1, y2] }}
            transition={{
              duration: w.dur,
              repeat: Infinity,
              repeatType: 'reverse',
              ease: 'linear',
              delay: w.delay,
            }}
          >
            <ellipse cx="0" cy="0" rx="2.4" ry="1.1" fill="#0f2a4a" opacity="0.15" />
            <rect x="-1.3" y="-6" width="2.6" height="5.6" rx="1.3" fill={color} />
            <circle cx="0" cy="-7.6" r="1.6" fill="#f1d3bb" />
          </motion.g>
        )
      })}
    </g>
  )
}

/* ---------- Clouds ---------- */

const CLOUDS = [
  { y: -30, scale: 1, dur: 95, delay: -10 },
  { y: 30, scale: 0.7, dur: 120, delay: -70 },
  { y: -80, scale: 0.85, dur: 105, delay: -45 },
]
const CLOUD_HEIGHT = 230
const CLOUD_FROM = -900
const CLOUD_TO = 900

function CloudShape() {
  return (
    <g fill="#ffffff">
      <ellipse cx="0" cy="0" rx="46" ry="15" />
      <ellipse cx="-20" cy="-8" rx="22" ry="14" />
      <ellipse cx="14" cy="-12" rx="26" ry="17" />
    </g>
  )
}

function drift(cloud, reduce) {
  if (reduce)
    return { initial: { x: -200 + cloud.y * 3 }, animate: undefined, transition: undefined }
  return {
    initial: { x: CLOUD_FROM },
    animate: { x: [CLOUD_FROM, CLOUD_TO] },
    transition: { duration: cloud.dur, repeat: Infinity, ease: 'linear', delay: cloud.delay },
  }
}

/** Cloud shadows: drawn on the ground, under the buildings. */
export function CloudShadows() {
  const reduce = useReducedMotion()
  return (
    <g aria-hidden="true" filter="url(#cf-blur)" pointerEvents="none">
      {CLOUDS.map((cloud) => (
        <motion.g key={cloud.y} {...drift(cloud, reduce)}>
          <ellipse
            cx="0"
            cy={cloud.y + CLOUD_HEIGHT}
            rx={70 * cloud.scale}
            ry={22 * cloud.scale}
            fill="#5b7593"
            opacity="0.09"
          />
        </motion.g>
      ))}
    </g>
  )
}

/** The clouds themselves: drawn above everything else, high over the city. */
export function Clouds() {
  const reduce = useReducedMotion()
  return (
    <g aria-hidden="true" pointerEvents="none" opacity="0.85">
      {CLOUDS.map((cloud) => (
        <motion.g key={cloud.y} {...drift(cloud, reduce)}>
          <g transform={`translate(0 ${cloud.y}) scale(${cloud.scale})`} filter="url(#cf-cloud)">
            <CloudShape />
          </g>
        </motion.g>
      ))}
    </g>
  )
}

/* ---------- Data links from the AI centre ---------- */

/**
 * Arcs in the sky from the top of the AI tower to each department building, with a pulse of
 * light travelling along each. Busy departments get a brighter, faster link.
 */
export function DataLinks({ sites, heights }) {
  const reduce = useReducedMotion()
  const ai = sites.find((site) => site.archetype === 'ai')
  if (!ai) return null
  const [ax, ay] = blockCenter(...ai.slot)
  const [sx, sy] = iso(ax, ay, 132)
  const targets = sites.filter((site) => site.kind === 'department' || site.link)
  return (
    <g aria-hidden="true" pointerEvents="none">
      {targets.map((site, index) => {
        const [bx, by] = blockCenter(...site.slot)
        const [tx, ty] = iso(bx, by, (heights[site.archetype] ?? 50) + 4)
        const mx = (sx + tx) / 2
        const my = Math.min(sy, ty) - 70
        const d = `M${sx.toFixed(1)} ${sy.toFixed(1)} Q${mx.toFixed(1)} ${my.toFixed(1)} ${tx.toFixed(1)} ${ty.toFixed(1)}`
        const busy = (site.incoming ?? 0) > 0
        return (
          <g key={site.id}>
            <path
              d={d}
              fill="none"
              stroke="url(#cf-link)"
              strokeWidth={busy ? 1.6 : 1}
              strokeOpacity={busy ? 0.9 : 0.45}
              strokeDasharray="1 5"
              strokeLinecap="round"
            />
            {reduce ? null : (
              <circle r={busy ? 3 : 2} fill={busy ? '#18a999' : '#7fb3df'}>
                <animateMotion
                  dur={`${busy ? 2.6 : 4.8}s`}
                  begin={`${(index * 0.7).toFixed(1)}s`}
                  repeatCount="indefinite"
                  path={d}
                />
                <animate
                  attributeName="opacity"
                  values="0;1;1;0"
                  keyTimes="0;0.1;0.85;1"
                  dur={`${busy ? 2.6 : 4.8}s`}
                  begin={`${(index * 0.7).toFixed(1)}s`}
                  repeatCount="indefinite"
                />
              </circle>
            )}
          </g>
        )
      })}
      {/* Broadcast rings from the tower's antenna */}
      {reduce
        ? null
        : [0, 1, 2].map((i) => (
            <ellipse
              key={i}
              cx={sx}
              cy={sy - 10}
              rx="10"
              ry="4"
              fill="none"
              stroke="#18a999"
              strokeWidth="1.2"
              className="cf-broadcast"
              style={{ animationDelay: `${i * 1.1}s` }}
            />
          ))}
    </g>
  )
}

/* ---------- Shared SVG definitions ---------- */

export function AtmosphereDefs() {
  return (
    <>
      <linearGradient id="cf-water" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#e4f1f8" />
        <stop offset="0.5" stopColor="#d6ebf4" />
        <stop offset="1" stopColor="#c8e3ef" />
      </linearGradient>
      <linearGradient id="cf-link" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#18a999" />
        <stop offset="1" stopColor="#1f6fe0" />
      </linearGradient>
      <filter id="cf-blur" x="-30%" y="-30%" width="160%" height="160%">
        <feGaussianBlur stdDeviation="5" />
      </filter>
      <filter id="cf-cloud" x="-40%" y="-60%" width="180%" height="220%">
        <feGaussianBlur stdDeviation="2.2" />
        <feDropShadow dx="0" dy="6" stdDeviation="6" floodColor="#5b7593" floodOpacity="0.12" />
      </filter>
    </>
  )
}
