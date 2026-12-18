/*
 * Isometric projection and street layout for the CivicFlow city.
 *
 * The city is planned on a flat grid ("plan" units) and projected to screen units with a
 * 2:1 isometric projection. The projection is linear, so moving something in the plan is the
 * same as moving it on screen by the projected vector; markers and vehicles rely on that.
 *
 * Roads run along every grid line that is a multiple of BLOCK. The 3 x 3 blocks between them
 * hold the buildings: the AI operations centre in the middle, the citizen hub and the municipal
 * office in two corners, and up to six department buildings in the rest.
 */

export const TILE_W = 64
export const TILE_H = 32
export const BLOCK = 4
export const BLOCKS = 3
export const SIZE = BLOCK * BLOCKS // 12 plan units across
export const ROAD_HALF = 0.42

/** Plan point (x, y) at height z to screen [sx, sy]. */
export function iso(x, y, z = 0) {
  return [((x - y) * TILE_W) / 2, ((x + y) * TILE_H) / 2 - z]
}

export function pts(list) {
  return list.map(([x, y, z]) => iso(x, y, z).join(',')).join(' ')
}

/** The screen area the whole city needs, with room for tall buildings and labels. */
export const VIEWBOX = { x: -470, y: -60, w: 940, h: 510 }
export const VIEWBOX_STRING = `${VIEWBOX.x} ${VIEWBOX.y} ${VIEWBOX.w} ${VIEWBOX.h}`

/** Centre of a block, in plan units. */
export function blockCenter(bx, by) {
  return [bx * BLOCK + BLOCK / 2, by * BLOCK + BLOCK / 2]
}

/** Where a block's building meets the street: the middle of the road along its front edge. */
export function blockEntrance(bx, by) {
  return [bx * BLOCK + BLOCK / 2, (by + 1) * BLOCK]
}

/**
 * Block slots. The order of DEPARTMENT_SLOTS is the order departments fill them, nearest to
 * the AI centre's exits first so that the busiest routes stay short and readable.
 */
export const LANDMARK_SLOTS = {
  ai: [1, 1],
  hub: [0, 2],
  office: [2, 0],
}
export const DEPARTMENT_SLOTS = [
  [2, 1],
  [1, 2],
  [0, 1],
  [1, 0],
  [2, 2],
  [0, 0],
]

/**
 * A street route between two points that lie on horizontal roads (y is a multiple of BLOCK),
 * travelling along the road grid: across, then along a cross street, then across again.
 * Returns plan points.
 */
export function streetRoute(from, to) {
  const [xa, ya] = from
  const [xb, yb] = to
  if (ya === yb) return [from, to]
  const mid = (xa + xb) / 2
  let cross = Math.round(mid / BLOCK) * BLOCK
  cross = Math.max(0, Math.min(SIZE, cross))
  // Never turn exactly at a start or end point's own x: it would make a zero-length leg.
  const route = [from, [cross, ya], [cross, yb], to]
  return route.filter(
    (point, index) =>
      index === 0 || point[0] !== route[index - 1][0] || point[1] !== route[index - 1][1],
  )
}

/** Joins route legs, dropping the repeated point where one leg ends and the next begins. */
export function joinRoutes(...legs) {
  const out = []
  for (const leg of legs) {
    for (const point of leg) {
      const last = out[out.length - 1]
      if (!last || last[0] !== point[0] || last[1] !== point[1]) out.push(point)
    }
  }
  return out
}

/** Screen-space keyframes for moving along a plan route at constant speed. */
export function routeKeyframes(route) {
  const screen = route.map(([x, y]) => iso(x, y))
  const lengths = [0]
  for (let i = 1; i < screen.length; i += 1) {
    const [x1, y1] = screen[i - 1]
    const [x2, y2] = screen[i]
    lengths.push(lengths[i - 1] + Math.hypot(x2 - x1, y2 - y1))
  }
  const total = lengths[lengths.length - 1] || 1
  return {
    x: screen.map(([sx]) => sx),
    y: screen.map(([, sy]) => sy),
    times: lengths.map((length) => length / total),
    length: total,
  }
}

/** SVG path data for a plan route. */
export function routePath(route) {
  return route
    .map(([x, y], index) => {
      const [sx, sy] = iso(x, y)
      return `${index === 0 ? 'M' : 'L'}${sx.toFixed(1)} ${sy.toFixed(1)}`
    })
    .join(' ')
}

/** A point as a percentage of the view box, for placing HTML over the drawing. */
export function toViewPercent([sx, sy], viewBox = VIEWBOX) {
  return {
    left: `${((sx - viewBox.x) / viewBox.w) * 100}%`,
    top: `${((sy - viewBox.y) / viewBox.h) * 100}%`,
  }
}
