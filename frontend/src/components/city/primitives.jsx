/* Isometric drawing primitives: boxes, cylinders, windows and trees. Decorative SVG only. */
import { iso, pts } from './iso'
import { WALL, shade } from './palette'

/** A box on the plan rectangle [x, x+w] x [y, y+d], from height z to z+h. */
export function IsoBox({ x, y, w, d, h, z = 0, top, left, right, stroke = WALL.line, opacity }) {
  const t = z + h
  return (
    <g opacity={opacity}>
      <polygon
        points={pts([
          [x, y + d, z],
          [x + w, y + d, z],
          [x + w, y + d, t],
          [x, y + d, t],
        ])}
        fill={left ?? WALL.left}
        stroke={stroke}
        strokeWidth="0.6"
        strokeLinejoin="round"
      />
      <polygon
        points={pts([
          [x + w, y, z],
          [x + w, y + d, z],
          [x + w, y + d, t],
          [x + w, y, t],
        ])}
        fill={right ?? WALL.right}
        stroke={stroke}
        strokeWidth="0.6"
        strokeLinejoin="round"
      />
      <polygon
        points={pts([
          [x, y, t],
          [x + w, y, t],
          [x + w, y + d, t],
          [x, y + d, t],
        ])}
        fill={top ?? WALL.top}
        stroke={stroke}
        strokeWidth="0.6"
        strokeLinejoin="round"
      />
    </g>
  )
}

/** A tinted box: the faces are shaded from one base colour. */
export function TintBox({ color, ...box }) {
  return (
    <IsoBox
      {...box}
      top={shade(color, 0.35)}
      left={color}
      right={shade(color, -0.16)}
      stroke={shade(color, -0.22)}
    />
  )
}

/** Rows of windows on the left (front-left) face of a box. */
export function WindowsLeft({ x, y, w, d, z0, z1, cols, rows, color = '#cfe0f3', inset = 0.14 }) {
  const out = []
  const face = y + d
  const cellW = (w - inset * 2) / cols
  const cellH = (z1 - z0) / rows
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const s0 = x + inset + c * cellW + cellW * 0.18
      const s1 = s0 + cellW * 0.64
      const za = z0 + r * cellH + cellH * 0.25
      const zb = za + cellH * 0.5
      out.push(
        <polygon
          key={`${r}-${c}`}
          points={pts([
            [s0, face, za],
            [s1, face, za],
            [s1, face, zb],
            [s0, face, zb],
          ])}
          fill={color}
        />,
      )
    }
  }
  return <g>{out}</g>
}

/** Rows of windows on the right (front-right) face of a box. */
export function WindowsRight({ x, y, w, d, z0, z1, cols, rows, color = '#b9cde4', inset = 0.14 }) {
  const out = []
  const face = x + w
  const cellD = (d - inset * 2) / cols
  const cellH = (z1 - z0) / rows
  for (let r = 0; r < rows; r += 1) {
    for (let c = 0; c < cols; c += 1) {
      const t0 = y + inset + c * cellD + cellD * 0.18
      const t1 = t0 + cellD * 0.64
      const za = z0 + r * cellH + cellH * 0.25
      const zb = za + cellH * 0.5
      out.push(
        <polygon
          key={`${r}-${c}`}
          points={pts([
            [face, t0, za],
            [face, t1, za],
            [face, t1, zb],
            [face, t0, zb],
          ])}
          fill={color}
        />,
      )
    }
  }
  return <g>{out}</g>
}

// A plan circle of radius r projects to an ellipse with these screen radii.
const RX = 32 * Math.SQRT2
const RY = 16 * Math.SQRT2

/** An upright cylinder: a tank, a tower, a fountain basin. */
export function IsoCylinder({ cx, cy, r, h, z = 0, body = '#e7edf4', top = '#ffffff', line }) {
  const [bx, by] = iso(cx, cy, z)
  const [, ty] = iso(cx, cy, z + h)
  const rx = r * RX
  const ry = r * RY
  const stroke = line ?? WALL.line
  return (
    <g>
      <ellipse cx={bx} cy={by} rx={rx} ry={ry} fill={body} stroke={stroke} strokeWidth="0.6" />
      <rect x={bx - rx} y={ty} width={rx * 2} height={by - ty} fill={body} />
      <line x1={bx - rx} y1={ty} x2={bx - rx} y2={by} stroke={stroke} strokeWidth="0.6" />
      <line x1={bx + rx} y1={ty} x2={bx + rx} y2={by} stroke={stroke} strokeWidth="0.6" />
      <ellipse cx={bx} cy={ty} rx={rx} ry={ry} fill={top} stroke={stroke} strokeWidth="0.6" />
    </g>
  )
}

/** A flat plan rectangle on the ground, such as a lawn, a plaza or a parking bay. */
export function GroundRect({ x, y, w, d, z = 0, fill, stroke }) {
  return (
    <polygon
      points={pts([
        [x, y, z],
        [x + w, y, z],
        [x + w, y + d, z],
        [x, y + d, z],
      ])}
      fill={fill}
      stroke={stroke}
      strokeWidth={stroke ? 0.8 : 0}
      strokeLinejoin="round"
    />
  )
}

/** A soft round tree with its shadow. `size` scales it. */
export function Tree({ x, y, size = 1, tone = 0 }) {
  const [sx, sy] = iso(x, y)
  const greens = [
    ['#8fcf9f', '#6fb884'],
    ['#a3d7a4', '#7fc08a'],
    ['#7cc39a', '#5eab7f'],
  ][tone % 3]
  return (
    <g>
      <ellipse
        cx={sx + 3 * size}
        cy={sy + 1}
        rx={9 * size}
        ry={4.2 * size}
        fill="#cfd8e2"
        opacity="0.7"
      />
      <rect
        x={sx - 1.2 * size}
        y={sy - 9 * size}
        width={2.4 * size}
        height={9 * size}
        rx="1"
        fill="#b9a48a"
      />
      <circle cx={sx} cy={sy - 15 * size} r={8.5 * size} fill={greens[1]} />
      <circle cx={sx - 2 * size} cy={sy - 17 * size} r={6 * size} fill={greens[0]} />
    </g>
  )
}

/** A street lamp. */
export function Lamp({ x, y }) {
  const [sx, sy] = iso(x, y)
  return (
    <g>
      <line x1={sx} y1={sy} x2={sx} y2={sy - 20} stroke="#9aa8b8" strokeWidth="1.2" />
      <circle cx={sx} cy={sy - 21} r="2.4" fill="#ffe7a3" />
    </g>
  )
}
