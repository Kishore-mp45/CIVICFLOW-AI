/*
 * The building styles. Each one is drawn around a block centre (cx, cy) in plan units and
 * reports its height, so labels and notifications can float just above the roof.
 */
import { iso, pts } from './iso'
import {
  GroundRect,
  IsoBox,
  IsoCylinder,
  Lamp,
  TintBox,
  WindowsLeft,
  WindowsRight,
} from './primitives'
import { shade } from './palette'

export function Water({ cx, cy, accent, roof }) {
  const x = cx - 1.15
  const y = cy - 0.75
  return (
    <g>
      <IsoBox x={x} y={y} w={1.9} d={1.6} h={34} top={roof} />
      <polygon
        points={pts([
          [x, y + 1.6, 8],
          [x + 1.9, y + 1.6, 8],
          [x + 1.9, y + 1.6, 12],
          [x, y + 1.6, 12],
        ])}
        fill={accent}
        opacity="0.75"
      />
      <WindowsLeft x={x} y={y} w={1.9} d={1.6} z0={14} z1={32} cols={4} rows={2} />
      <WindowsRight x={x} y={y} w={1.9} d={1.6} z0={14} z1={32} cols={3} rows={2} />
      {/* Water tower on legs */}
      {[
        [0.0, 0.0],
        [0.5, 0.0],
        [0.0, 0.5],
        [0.5, 0.5],
      ].map(([dx, dy]) => {
        const [lx, ly] = iso(cx + 0.65 + dx, cy - 1.0 + dy)
        return (
          <line
            key={`${dx}${dy}`}
            x1={lx}
            y1={ly}
            x2={lx}
            y2={ly - 44}
            stroke="#9fb1c4"
            strokeWidth="1.4"
          />
        )
      })}
      <IsoCylinder
        cx={cx + 0.9}
        cy={cy - 0.75}
        r={0.45}
        z={44}
        h={22}
        body={shade(accent, 0.55)}
        top={shade(accent, 0.78)}
        line={shade(accent, 0.1)}
      />
    </g>
  )
}

export function Power({ cx, cy, accent, roof }) {
  const x = cx - 1.0
  const y = cy - 0.9
  return (
    <g>
      <IsoBox x={x} y={y} w={2.0} d={1.8} h={44} top={roof} />
      <WindowsLeft x={x} y={y} w={2.0} d={1.8} z0={6} z1={40} cols={4} rows={3} />
      <WindowsRight x={x} y={y} w={2.0} d={1.8} z0={6} z1={40} cols={3} rows={3} />
      {[0, 1, 2].map((i) => (
        <polygon
          key={i}
          points={pts([
            [x + 0.2 + i * 0.6, y + 0.25, 46],
            [x + 0.7 + i * 0.6, y + 0.25, 46],
            [x + 0.7 + i * 0.6, y + 1.5, 50],
            [x + 0.2 + i * 0.6, y + 1.5, 50],
          ])}
          fill={shade(accent, -0.05)}
          opacity="0.85"
          stroke="#ffffff"
          strokeWidth="0.6"
        />
      ))}
      <Lamp x={cx - 1.5} y={cy + 1.3} />
      <Lamp x={cx + 1.4} y={cy + 1.3} />
    </g>
  )
}

export function Roads({ cx, cy, accent, roof }) {
  const x = cx - 1.3
  const y = cy - 0.8
  const doors = [0, 1, 2]
  return (
    <g>
      <GroundRect x={cx - 1.5} y={cy + 0.85} w={3} d={0.7} fill="#eef1f5" />
      <IsoBox x={x} y={y} w={2.6} d={1.6} h={26} top={roof} />
      {doors.map((i) => (
        <polygon
          key={i}
          points={pts([
            [x + 0.2 + i * 0.82, y + 1.6, 0],
            [x + 0.8 + i * 0.82, y + 1.6, 0],
            [x + 0.8 + i * 0.82, y + 1.6, 16],
            [x + 0.2 + i * 0.82, y + 1.6, 16],
          ])}
          fill={shade(accent, 0.35)}
          stroke={shade(accent, 0.1)}
          strokeWidth="0.6"
        />
      ))}
      <polygon
        points={pts([
          [x, y + 1.6, 20],
          [x + 2.6, y + 1.6, 20],
          [x + 2.6, y + 1.6, 23],
          [x, y + 1.6, 23],
        ])}
        fill={accent}
      />
      {/* Cones */}
      {[0, 1, 2].map((i) => {
        const [sx, sy] = iso(cx - 1.1 + i * 0.6, cy + 1.25)
        return (
          <path key={i} d={`M${sx - 3} ${sy} L${sx} ${sy - 9} L${sx + 3} ${sy} Z`} fill="#f08c4a" />
        )
      })}
    </g>
  )
}

export function Sanitation({ cx, cy, accent, roof }) {
  const x = cx - 1.1
  const y = cy - 0.9
  return (
    <g>
      <IsoBox x={x} y={y} w={2.1} d={1.6} h={30} top={roof} />
      <GroundRect x={x + 0.2} y={y + 0.2} w={1.7} d={1.2} z={30.5} fill={shade(accent, 0.55)} />
      <WindowsLeft x={x} y={y} w={2.1} d={1.6} z0={6} z1={26} cols={4} rows={2} />
      <WindowsRight x={x} y={y} w={2.1} d={1.6} z0={6} z1={26} cols={3} rows={2} />
      {[accent, '#5b9bd5', '#9aa8b8'].map((color, i) => (
        <TintBox
          key={color}
          color={color}
          x={cx - 1.0 + i * 0.5}
          y={cy + 0.95}
          w={0.32}
          d={0.32}
          h={10}
        />
      ))}
    </g>
  )
}

export function Drainage({ cx, cy, accent, roof }) {
  const x = cx - 1.2
  const y = cy - 0.6
  return (
    <g>
      <IsoBox x={x} y={y} w={1.7} d={1.5} h={28} top={roof} />
      <WindowsLeft x={x} y={y} w={1.7} d={1.5} z0={6} z1={24} cols={3} rows={2} />
      <WindowsRight x={x} y={y} w={1.7} d={1.5} z0={6} z1={24} cols={3} rows={2} />
      <IsoCylinder
        cx={cx + 0.95}
        cy={cy - 0.55}
        r={0.55}
        h={18}
        body={shade(accent, 0.6)}
        top={shade(accent, 0.8)}
        line={shade(accent, 0.15)}
      />
      <IsoCylinder
        cx={cx + 0.95}
        cy={cy + 0.75}
        r={0.38}
        h={12}
        body={shade(accent, 0.6)}
        top={shade(accent, 0.8)}
        line={shade(accent, 0.15)}
      />
    </g>
  )
}

export function Municipal({ cx, cy, accent, roof }) {
  const x = cx - 1.3
  const y = cy - 0.9
  const [dx, dy] = iso(cx - 0.25, cy - 0.15, 50)
  return (
    <g>
      <IsoBox x={x} y={y} w={2.6} d={1.9} h={8} />
      <IsoBox x={x + 0.15} y={y + 0.15} w={2.3} d={1.6} h={30} z={8} top={roof} />
      {[0, 1, 2, 3, 4].map((i) => (
        <IsoBox
          key={i}
          x={x + 0.3 + i * 0.47}
          y={y + 1.75}
          w={0.12}
          d={0.12}
          h={22}
          z={8}
          top="#ffffff"
          left="#ffffff"
          right="#e8edf3"
        />
      ))}
      <IsoBox x={x + 0.6} y={y + 0.4} w={1.4} d={1.0} h={12} z={38} top={roof} />
      <path
        d={`M${dx - 22} ${dy} A22 18 0 0 1 ${dx + 22} ${dy} Z`}
        fill={shade(accent, 0.6)}
        stroke={shade(accent, 0.2)}
        strokeWidth="0.6"
      />
      <line x1={dx} y1={dy - 18} x2={dx} y2={dy - 36} stroke="#8796a8" strokeWidth="1.2" />
      <path d={`M${dx} ${dy - 36} l12 3 l-12 4 Z`} fill={accent} />
    </g>
  )
}

export function Services({ cx, cy, accent, roof }) {
  const x = cx - 0.75
  const y = cy - 0.75
  return (
    <g>
      <IsoBox x={cx - 1.1} y={cy - 1.0} w={2.2} d={2.0} h={10} />
      <IsoBox x={x} y={y} w={1.4} d={1.4} h={84} z={10} top={roof} />
      <WindowsLeft x={x} y={y} w={1.4} d={1.4} z0={14} z1={90} cols={3} rows={7} />
      <WindowsRight x={x} y={y} w={1.4} d={1.4} z0={14} z1={90} cols={3} rows={7} />
      <polygon
        points={pts([
          [x, y + 1.4, 88],
          [x + 1.4, y + 1.4, 88],
          [x + 1.4, y + 1.4, 92],
          [x, y + 1.4, 92],
        ])}
        fill={accent}
      />
    </g>
  )
}

/** The AI operations centre: a glass tower with a slowly turning halo. */
export function AiCenter({ cx, cy }) {
  const x = cx - 0.9
  const y = cy - 0.9
  const [hx, hy] = iso(cx, cy, 128)
  return (
    <g>
      <IsoBox x={cx - 1.35} y={cy - 1.35} w={2.7} d={2.7} h={8} />
      <IsoBox
        x={x}
        y={y}
        w={1.8}
        d={1.8}
        h={112}
        z={8}
        top="#e8f6ff"
        left="url(#cf-glass-left)"
        right="url(#cf-glass-right)"
        stroke="#9cc4e8"
      />
      {[24, 48, 72, 96].map((z) => (
        <polyline
          key={z}
          points={pts([
            [x, y + 1.8, z],
            [x + 1.8, y + 1.8, z],
            [x + 1.8, y, z],
          ])}
          fill="none"
          stroke="#ffffff"
          strokeOpacity="0.7"
          strokeWidth="0.8"
        />
      ))}
      <line x1={hx} y1={hy + 8} x2={hx} y2={hy - 14} stroke="#7fb3df" strokeWidth="1.4" />
      <circle cx={hx} cy={hy - 15} r="3" fill="#18a999" className="cf-blink" />
      <ellipse
        cx={hx}
        cy={hy + 6}
        rx="40"
        ry="14"
        fill="none"
        stroke="#18a999"
        strokeWidth="1.4"
        strokeDasharray="6 10"
        className="cf-halo"
      />
    </g>
  )
}

/** The citizen hub: an open plaza with a fountain and a help kiosk, where grievances start. */
export function Hub({ cx, cy, accent }) {
  return (
    <g>
      <GroundRect x={cx - 1.6} y={cy - 1.6} w={3.2} d={3.2} fill="#f4f7fb" stroke="#e1e7ef" />
      <IsoCylinder cx={cx - 0.2} cy={cy - 0.1} r={0.75} h={5} body="#e6edf5" top="#cfe6fb" />
      <IsoCylinder cx={cx - 0.2} cy={cy - 0.1} r={0.18} z={5} h={9} body="#ffffff" top="#e7f3ff" />
      <TintBox color={shade(accent, 0.25)} x={cx + 0.6} y={cy + 0.55} w={0.7} d={0.6} h={16} />
      <IsoBox x={cx - 1.3} y={cy + 1.0} w={0.7} d={0.16} h={3} />
      <IsoBox x={cx + 1.0} y={cy - 1.3} w={0.16} d={0.7} h={3} />
      {[
        [cx - 1.0, cy - 0.9],
        [cx + 0.4, cy - 1.1],
        [cx - 1.2, cy + 0.4],
        [cx + 0.1, cy + 0.9],
      ].map(([px, py]) => {
        const [sx, sy] = iso(px, py)
        return (
          <g key={`${px}${py}`}>
            <rect x={sx - 1.6} y={sy - 7} width="3.2" height="6" rx="1.6" fill="#7e8fa3" />
            <circle cx={sx} cy={sy - 9} r="2" fill="#7e8fa3" />
          </g>
        )
      })}
    </g>
  )
}
