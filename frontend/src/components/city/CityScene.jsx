/*
 * The miniature city: streets, blocks, buildings, traffic, grievance routes and markers.
 *
 * It only draws what it is given. The landing page feeds it an illustration; the city dashboard
 * feeds it live departments and grievances from the API (see features/city/cityModel.js).
 */
import { AnimatePresence, animate, motion, useReducedMotion } from 'framer-motion'
import { useEffect, useMemo, useRef, useState } from 'react'

import { cn } from '@/lib/utils'

import { BUILDINGS } from './registry'
import {
  BLOCK,
  BLOCKS,
  DEPARTMENT_SLOTS,
  LANDMARK_SLOTS,
  ROAD_HALF,
  SIZE,
  VIEWBOX,
  blockCenter,
  iso,
  pts,
  routeKeyframes,
  routePath,
} from './iso'
import {
  AtmosphereDefs,
  CloudShadows,
  Clouds,
  DataLinks,
  Shadows,
  Surroundings,
  Walkers,
} from './atmosphere'
import { MARKER_COLORS, ROUTE_COLORS } from './palette'
import { GroundRect, Tree } from './primitives'

const HEIGHTS = Object.fromEntries(
  Object.entries(BUILDINGS).map(([key, value]) => [key, value.height]),
)

const LINES = Array.from({ length: BLOCKS + 1 }, (_, i) => i * BLOCK)

/* ---------- Ground, streets and parks ---------- */

function Ground() {
  const m = 0.9
  return (
    <g>
      <polygon
        points={pts([
          [-m, -m, -10],
          [SIZE + m, -m, -10],
          [SIZE + m, SIZE + m, -10],
          [-m, SIZE + m, -10],
        ])}
        fill="#dfe6ee"
        filter="url(#cf-soft-shadow)"
      />
      {/* Plate edges give the city a little thickness */}
      <polygon
        points={pts([
          [-m, SIZE + m, 0],
          [SIZE + m, SIZE + m, 0],
          [SIZE + m, SIZE + m, -10],
          [-m, SIZE + m, -10],
        ])}
        fill="#e4eaf1"
      />
      <polygon
        points={pts([
          [SIZE + m, -m, 0],
          [SIZE + m, SIZE + m, 0],
          [SIZE + m, SIZE + m, -10],
          [SIZE + m, -m, -10],
        ])}
        fill="#d3dce6"
      />
      <polygon
        points={pts([
          [-m, -m],
          [SIZE + m, -m],
          [SIZE + m, SIZE + m],
          [-m, SIZE + m],
        ])}
        fill="#eef2f6"
      />
    </g>
  )
}

function Streets() {
  const r = ROAD_HALF
  const ext = 0.9
  return (
    <g>
      {LINES.map((v) => (
        <GroundRect key={`h${v}`} x={-ext} y={v - r} w={SIZE + ext * 2} d={r * 2} fill="#ffffff" />
      ))}
      {LINES.map((v) => (
        <GroundRect key={`v${v}`} x={v - r} y={-ext} w={r * 2} d={SIZE + ext * 2} fill="#ffffff" />
      ))}
      <g stroke="#dde4ec" strokeWidth="1" strokeDasharray="5 7" fill="none">
        {LINES.map((v) => {
          const [x1, y1] = iso(-ext, v)
          const [x2, y2] = iso(SIZE + ext, v)
          const [x3, y3] = iso(v, -ext)
          const [x4, y4] = iso(v, SIZE + ext)
          return (
            <g key={v}>
              <line x1={x1} y1={y1} x2={x2} y2={y2} />
              <line x1={x3} y1={y3} x2={x4} y2={y4} />
            </g>
          )
        })}
      </g>
      {/* Crossings */}
      {LINES.flatMap((a) =>
        LINES.map((b) => (
          <GroundRect key={`c${a}-${b}`} x={a - r} y={b - r} w={r * 2} d={r * 2} fill="#ffffff" />
        )),
      )}
    </g>
  )
}

function BlockTile({ bx, by, park }) {
  const r = ROAD_HALF + 0.08
  const x = bx * BLOCK + r
  const y = by * BLOCK + r
  const w = BLOCK - r * 2
  return (
    <g>
      <GroundRect
        x={x}
        y={y}
        w={w}
        d={w}
        z={1.5}
        fill={park ? '#dcefe0' : '#f7f9fc'}
        stroke="#e3e9f0"
      />
      {park ? null : (
        <GroundRect x={x + 0.12} y={y + 0.12} w={w - 0.24} d={0.35} z={1.6} fill="#e3f1e6" />
      )}
    </g>
  )
}

function parkTrees(bx, by) {
  const [cx, cy] = blockCenter(bx, by)
  return [
    [cx - 1.0, cy - 1.0, 1.1, 0],
    [cx + 0.6, cy - 1.1, 0.9, 1],
    [cx - 1.1, cy + 0.5, 0.95, 2],
    [cx + 0.2, cy + 0.1, 1.2, 0],
    [cx + 1.1, cy + 0.9, 0.85, 1],
    [cx - 0.2, cy + 1.2, 0.9, 2],
  ]
}

function edgeTrees(bx, by) {
  const [cx, cy] = blockCenter(bx, by)
  return [
    [cx - 1.45, cy + 1.45, 0.7, 1],
    [cx + 1.45, cy - 1.45, 0.7, 2],
    [cx + 1.45, cy + 1.45, 0.6, 0],
  ]
}

/* ---------- Traffic ---------- */

const CAR_COLORS = ['#ffffff', '#cfe3fb', '#d4f0ec', '#e6ebf1', '#ffffff', '#dce9fb']

function Car({ alongX, color }) {
  const w = alongX ? 0.55 : 0.28
  const d = alongX ? 0.28 : 0.55
  const x = -w / 2
  const y = -d / 2
  return (
    <g>
      <ellipse cx="2" cy="2" rx="11" ry="5" fill="#9aa9ba" opacity="0.25" />
      <polygon
        points={pts([
          [x, y + d, 0],
          [x + w, y + d, 0],
          [x + w, y + d, 6],
          [x, y + d, 6],
        ])}
        fill={color}
        stroke="#b7c3d1"
        strokeWidth="0.5"
      />
      <polygon
        points={pts([
          [x + w, y, 0],
          [x + w, y + d, 0],
          [x + w, y + d, 6],
          [x + w, y, 6],
        ])}
        fill="#d6dee8"
        stroke="#b7c3d1"
        strokeWidth="0.5"
      />
      <polygon
        points={pts([
          [x, y, 6],
          [x + w, y, 6],
          [x + w, y + d, 6],
          [x, y + d, 6],
        ])}
        fill="#ffffff"
        stroke="#b7c3d1"
        strokeWidth="0.5"
      />
      <polygon
        points={pts([
          [x + w * 0.25, y + d * 0.2, 6.2],
          [x + w * 0.75, y + d * 0.2, 6.2],
          [x + w * 0.75, y + d * 0.8, 6.2],
          [x + w * 0.25, y + d * 0.8, 6.2],
        ])}
        fill="#9cc3ec"
      />
    </g>
  )
}

function Traffic() {
  const reduce = useReducedMotion()
  const cars = useMemo(() => {
    const list = []
    LINES.forEach((v, i) => {
      // Two cars per street, one in each direction, with deterministic timing.
      list.push({
        id: `h${v}a`,
        alongX: true,
        from: [-0.8, v + 0.16],
        to: [SIZE + 0.8, v + 0.16],
        dur: 15 + i * 2.3,
        delay: i * 1.7,
      })
      list.push({
        id: `h${v}b`,
        alongX: true,
        from: [SIZE + 0.8, v - 0.16],
        to: [-0.8, v - 0.16],
        dur: 18 + i * 1.9,
        delay: 3 + i * 2.2,
      })
      list.push({
        id: `v${v}a`,
        alongX: false,
        from: [v - 0.16, -0.8],
        to: [v - 0.16, SIZE + 0.8],
        dur: 16 + i * 2.1,
        delay: 1 + i * 1.3,
      })
      list.push({
        id: `v${v}b`,
        alongX: false,
        from: [v + 0.16, SIZE + 0.8],
        to: [v + 0.16, -0.8],
        dur: 19 + i * 1.5,
        delay: 5 + i * 1.1,
      })
    })
    return list
  }, [])

  if (reduce) return null
  return (
    <g aria-hidden="true">
      {cars.map((car, index) => {
        const [x1, y1] = iso(...car.from)
        const [x2, y2] = iso(...car.to)
        return (
          <motion.g
            key={car.id}
            initial={{ x: x1, y: y1, opacity: 0 }}
            animate={{ x: [x1, x2], y: [y1, y2], opacity: [0, 1, 1, 0] }}
            transition={{
              x: { duration: car.dur, repeat: Infinity, ease: 'linear', delay: car.delay },
              y: { duration: car.dur, repeat: Infinity, ease: 'linear', delay: car.delay },
              opacity: {
                duration: car.dur,
                repeat: Infinity,
                times: [0, 0.06, 0.94, 1],
                delay: car.delay,
              },
            }}
          >
            <Car alongX={car.alongX} color={CAR_COLORS[index % CAR_COLORS.length]} />
          </motion.g>
        )
      })}
    </g>
  )
}

/* ---------- Routes and grievance markers ---------- */

function Route({ route, emphasis }) {
  const color = ROUTE_COLORS[route.tone] ?? ROUTE_COLORS.idle
  const d = routePath(route.path)
  return (
    <g opacity={emphasis === 'dim' ? 0.25 : 1}>
      <path
        d={d}
        fill="none"
        stroke={color}
        strokeOpacity="0.16"
        strokeWidth={emphasis === 'focus' ? 16 : 11}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d={d}
        fill="none"
        stroke={color}
        strokeWidth={emphasis === 'focus' ? 3.4 : 2.4}
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeDasharray={route.tone === 'resolved' ? undefined : '2 9'}
        className={route.tone === 'resolved' ? undefined : 'cf-flow'}
      />
    </g>
  )
}

function MarkerShape({ color, size = 1, ring, selected }) {
  return (
    <g transform="translate(0 -12)">
      <ellipse cx="0" cy="12" rx={6 * size} ry={3 * size} fill="#0f2a4a" opacity="0.12" />
      <circle r={13 * size} fill={color} opacity="0.18" className="cf-pulse" />
      {ring ? <circle r={9.5 * size} fill="none" stroke={ring} strokeWidth="2" /> : null}
      <circle r={6.5 * size} fill={color} stroke="#ffffff" strokeWidth="2" />
      {selected ? (
        <circle
          r={15 * size}
          fill="none"
          stroke="#0f2a4a"
          strokeWidth="1.5"
          strokeDasharray="3 3"
        />
      ) : null}
    </g>
  )
}

function interactiveProps(label, onActivate) {
  if (!onActivate) return {}
  return {
    role: 'button',
    tabIndex: 0,
    'aria-label': label,
    style: { cursor: 'pointer' },
    onClick: onActivate,
    onKeyDown: (event) => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault()
        onActivate()
      }
    },
  }
}

function Marker({ marker, selected, onSelect }) {
  const reduce = useReducedMotion()
  const frames = useMemo(() => routeKeyframes(marker.path), [marker.path])
  const color = MARKER_COLORS[marker.tone] ?? MARKER_COLORS.processing
  const size = marker.priority === 'critical' ? 1.25 : marker.priority === 'high' ? 1.1 : 1
  const ring =
    marker.priority === 'critical' ? '#e5484d' : marker.priority === 'high' ? '#f08c4a' : null
  const end = frames.x.length - 1
  const moving = !reduce && marker.mode !== 'park' && frames.x.length > 1
  const duration = Math.max(4, frames.length / (marker.speed ?? 75))
  const hit = <circle r="16" cy="-12" fill="transparent" />

  const body = (
    <>
      {hit}
      <MarkerShape color={color} size={size} ring={ring} selected={selected} />
    </>
  )
  const props = interactiveProps(marker.label, onSelect ? () => onSelect(marker) : null)

  if (!moving) {
    return (
      <g transform={`translate(${frames.x[end]} ${frames.y[end]})`} {...props}>
        <g className={marker.tone === 'resolved' ? undefined : 'cf-bob'}>{body}</g>
        {marker.tone === 'resolved' ? (
          <path
            d="M-3 -12 l2.2 2.4 l4.2 -4.6"
            fill="none"
            stroke="#fff"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        ) : null}
      </g>
    )
  }

  const once = marker.mode === 'arrive'
  return (
    <motion.g
      initial={{ x: frames.x[0], y: frames.y[0] }}
      animate={{ x: frames.x, y: frames.y }}
      transition={{
        duration,
        times: frames.times,
        ease: 'linear',
        delay: marker.delay ?? 0,
        repeat: once ? 0 : Infinity,
        repeatDelay: once ? 0 : (marker.repeatDelay ?? 1.6),
      }}
      {...props}
    >
      {body}
    </motion.g>
  )
}

/* ---------- Buildings and labels ---------- */

function Label({ x, y, text, accent, count, countLabel, emphasis }) {
  const width = Math.max(56, text.length * 6.3 + (count ? 34 : 20))
  return (
    <g transform={`translate(${x} ${y}) scale(1.2)`} pointerEvents="none">
      <line x1="0" y1="0" x2="0" y2="10" stroke="#c4cfdb" strokeWidth="1" />
      <g transform={`translate(${-width / 2} -24)`}>
        <rect
          width={width}
          height="22"
          rx="11"
          fill="#ffffff"
          stroke={emphasis ? accent : '#e1e7ef'}
          strokeWidth={emphasis ? 1.6 : 1}
          filter="url(#cf-label-shadow)"
        />
        <circle cx="12" cy="11" r="3.5" fill={accent} />
        <text
          x="21"
          y="15"
          fontSize="11"
          fontWeight="600"
          fill="#1c2b3d"
          fontFamily="var(--font-sans)"
        >
          {text}
        </text>
        {count ? (
          <g transform={`translate(${width - 15} 11)`}>
            <circle r="13" fill={accent} opacity="0.25" className="cf-pulse" />
            <circle r="8.5" fill={accent} />
            <text
              y="3.5"
              textAnchor="middle"
              fontSize="10"
              fontWeight="700"
              fill="#fff"
              fontFamily="var(--font-sans)"
              aria-label={countLabel}
            >
              {count > 99 ? '99+' : count}
            </text>
          </g>
        ) : null}
      </g>
    </g>
  )
}

function Site({ site, selected, dimmed, onSelect, order = 0 }) {
  const [bx, by] = site.slot
  const [cx, cy] = blockCenter(bx, by)
  const building = BUILDINGS[site.archetype] ?? BUILDINGS.services
  const { Component } = building
  const [lx, ly] = iso(cx, cy, building.height + 14)
  const [gx, gy] = iso(cx, cy)
  const props = interactiveProps(
    site.ariaLabel ?? site.label,
    onSelect ? () => onSelect(site) : null,
  )

  return (
    <motion.g
      {...props}
      whileHover={onSelect ? { y: -5 } : undefined}
      whileFocus={onSelect ? { y: -5 } : undefined}
      initial={{ opacity: 0, y: 40 }}
      animate={{ opacity: dimmed ? 0.45 : 1, y: 0 }}
      transition={{
        type: 'spring',
        stiffness: 320,
        damping: 22,
        opacity: { duration: 0.6, delay: 0.25 + order * 0.09 },
        y: { type: 'spring', stiffness: 120, damping: 14, delay: 0.25 + order * 0.09 },
      }}
      className="cf-site"
    >
      {selected ? (
        <ellipse
          cx={gx}
          cy={gy}
          rx="92"
          ry="46"
          fill={site.accent}
          opacity="0.12"
          stroke={site.accent}
          strokeOpacity="0.5"
          strokeDasharray="4 6"
        />
      ) : null}
      <Component cx={cx} cy={cy} accent={site.accent} roof={site.roof} />
      {site.label ? (
        <Label
          x={lx}
          y={ly}
          text={site.label}
          accent={site.accent}
          count={site.incoming}
          countLabel={site.incomingLabel}
          emphasis={selected}
        />
      ) : null}
    </motion.g>
  )
}

/* ---------- Floating notifications ---------- */

function Bubble({ bubble }) {
  const [x, y] = iso(bubble.at[0], bubble.at[1], bubble.z ?? 60)
  const width = Math.max(120, bubble.text.length * 6 + 34)
  const color = ROUTE_COLORS[bubble.tone] ?? ROUTE_COLORS.active
  return (
    <motion.g
      initial={{ opacity: 0, y: y + 12, x }}
      animate={{ opacity: 1, y, x }}
      exit={{ opacity: 0 }}
      transition={{ duration: 0.5, ease: 'easeOut' }}
      pointerEvents="none"
    >
      <g transform={`translate(${-width / 2} -30)`} className="cf-float">
        <rect width={width} height="26" rx="13" fill="#ffffff" filter="url(#cf-label-shadow)" />
        <circle cx="14" cy="13" r="5" fill={color} />
        <text
          x="26"
          y="17"
          fontSize="11"
          fontWeight="600"
          fill="#1c2b3d"
          fontFamily="var(--font-sans)"
        >
          {bubble.text}
        </text>
      </g>
    </motion.g>
  )
}

/* ---------- The scene ---------- */

const DEFAULT_BOX = [VIEWBOX.x, VIEWBOX.y, VIEWBOX.w, VIEWBOX.h]

function cameraBox(focus, zoom, shiftX = 0, base = DEFAULT_BOX) {
  if (!focus) return base
  const [sx, sy] = iso(focus[0], focus[1], 40)
  const w = base[2] / zoom
  const h = base[3] / zoom
  // shiftX moves the focus left of centre, e.g. to keep it clear of a panel on the right.
  const x = sx - w / 2 + w * shiftX
  const y = sy - h / 2
  return [x, y, w, h]
}

/** Where the opening fly-in starts: further out and higher, looking down on the city. */
function introBox(base) {
  const [x, y, w, h] = base
  const k = 1.6
  return [x + w / 2 - (w * k) / 2, y + h / 2 - (h * k) / 2 - h * 0.35, w * k, h * k]
}

const boxString = (box) => box.map((n) => n.toFixed(2)).join(' ')

/**
 * @param sites      buildings: { id, slot:[bx,by], archetype, label, accent, roof, incoming }
 * @param routes     { id, path:[[x,y],...], tone }
 * @param markers    { id, path, mode:'travel'|'park'|'arrive', tone, priority, label, delay }
 * @param bubbles    floating notifications: { id, at:[x,y], z, text, tone }
 * @param focus      plan point the camera moves to, or null for the whole city
 * @param baseBox    the whole-city camera [x, y, w, h]; defaults to a snug frame
 * @param fit        'contain' keeps the whole frame visible; 'cover' fills the element
 * @param ambient    lake, clouds, people and data links
 */
export function CityScene({
  sites = [],
  routes = [],
  markers = [],
  bubbles = [],
  selectedSiteId = null,
  selectedMarkerId = null,
  focusRouteIds = null,
  focus = null,
  zoom = 1.7,
  focusShift = 0,
  traffic = true,
  ambient = true,
  fit = 'contain',
  baseBox = DEFAULT_BOX,
  onSelectSite,
  onSelectMarker,
  title,
  className,
}) {
  const svgRef = useRef(null)
  const reduce = useReducedMotion()
  const startBox = reduce ? baseBox : introBox(baseBox)
  const boxRef = useRef(startBox)
  const firstMove = useRef(true)
  // The lake, clouds and people arrive just after the first paint, so the buildings, routes
  // and labels (the parts people read) render first.
  const [lively, setLively] = useState(false)
  useEffect(() => {
    if (!ambient) return undefined
    const timer = setTimeout(() => setLively(true), 700)
    return () => clearTimeout(timer)
  }, [ambient])
  const life = ambient && lively

  useEffect(() => {
    const target = cameraBox(focus, zoom, focusShift, baseBox)
    const from = boxRef.current
    const intro = firstMove.current
    firstMove.current = false
    const svg = svgRef.current
    if (!svg) return undefined
    const apply = (box) => {
      boxRef.current = box
      svg.setAttribute('viewBox', boxString(box))
    }
    if (reduce) {
      apply(target)
      return undefined
    }
    const controls = animate(0, 1, {
      duration: intro ? 2.4 : 0.9,
      ease: intro ? [0.16, 1, 0.3, 1] : [0.22, 0.8, 0.2, 1],
      onUpdate: (t) => apply(from.map((value, i) => value + (target[i] - value) * t)),
    })
    return () => controls.stop()
    // focus is an array; compare by value
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focus?.[0], focus?.[1], zoom, focusShift, reduce, ...baseBox])

  const usedSlots = new Set(sites.map((site) => site.slot.join(',')))
  const allSlots = [...Object.values(LANDMARK_SLOTS), ...DEPARTMENT_SLOTS]
  const parks = allSlots.filter((slot) => !usedSlots.has(slot.join(',')))

  // Trees and buildings are drawn back to front so nearer ones overlap farther ones.
  const scenery = [
    ...parks.flatMap(([bx, by]) =>
      parkTrees(bx, by).map(([x, y, s, t]) => ({
        depth: x + y,
        key: `p${x}-${y}`,
        node: <Tree x={x} y={y} size={s} tone={t} />,
      })),
    ),
    ...sites.flatMap((site) =>
      edgeTrees(...site.slot).map(([x, y, s, t]) => ({
        depth: x + y,
        key: `e${x}-${y}`,
        node: <Tree x={x} y={y} size={s} tone={t} />,
      })),
    ),
    ...sites.map((site, order) => {
      const [cx, cy] = blockCenter(...site.slot)
      return {
        depth: cx + cy,
        key: `s${site.id}`,
        node: (
          <Site
            site={site}
            selected={site.id === selectedSiteId}
            dimmed={
              selectedSiteId != null && site.id !== selectedSiteId && site.kind === 'department'
            }
            onSelect={onSelectSite}
            order={order}
          />
        ),
      }
    }),
  ].sort((a, b) => a.depth - b.depth)

  const focusSet = focusRouteIds ? new Set(focusRouteIds) : null

  return (
    <svg
      ref={svgRef}
      viewBox={boxString(startBox)}
      preserveAspectRatio={fit === 'cover' ? 'xMidYMid slice' : 'xMidYMid meet'}
      className={cn('block w-full select-none', className ?? 'h-auto')}
      role={title ? 'img' : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
    >
      <defs>
        <filter id="cf-soft-shadow" x="-20%" y="-20%" width="140%" height="160%">
          <feDropShadow dx="0" dy="22" stdDeviation="22" floodColor="#5b7593" floodOpacity="0.22" />
        </filter>
        <filter id="cf-label-shadow" x="-20%" y="-40%" width="140%" height="200%">
          <feDropShadow dx="0" dy="2" stdDeviation="2.5" floodColor="#1c3554" floodOpacity="0.14" />
        </filter>
        <linearGradient id="cf-glass-left" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#bfe3ff" />
          <stop offset="1" stopColor="#e6f5ff" />
        </linearGradient>
        <linearGradient id="cf-glass-right" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#8ec7f2" />
          <stop offset="1" stopColor="#bfe6f0" />
        </linearGradient>
        <AtmosphereDefs />
      </defs>

      {ambient ? <Surroundings /> : null}
      <Ground />
      <Streets />
      {Array.from({ length: BLOCKS }, (_, bx) =>
        Array.from({ length: BLOCKS }, (_, by) => (
          <BlockTile key={`${bx}-${by}`} bx={bx} by={by} park={!usedSlots.has(`${bx},${by}`)} />
        )),
      )}

      {life ? <CloudShadows /> : null}
      <Shadows sites={sites} heights={HEIGHTS} />

      <g>
        {routes.map((route) => (
          <Route
            key={route.id}
            route={route}
            emphasis={focusSet ? (focusSet.has(route.id) ? 'focus' : 'dim') : 'normal'}
          />
        ))}
      </g>

      {traffic ? <Traffic /> : null}
      {life ? <Walkers /> : null}

      {scenery.map((item) => (
        <g key={item.key}>{item.node}</g>
      ))}

      {life ? <DataLinks sites={sites} heights={HEIGHTS} /> : null}

      <g>
        {markers.map((marker) => (
          <Marker
            key={`${marker.id}-${marker.mode}`}
            marker={marker}
            selected={marker.id === selectedMarkerId}
            onSelect={onSelectMarker}
          />
        ))}
      </g>

      <g>
        <AnimatePresence>
          {bubbles.map((bubble) => (
            <Bubble key={bubble.id} bubble={bubble} />
          ))}
        </AnimatePresence>
      </g>

      {life ? <Clouds /> : null}
    </svg>
  )
}
