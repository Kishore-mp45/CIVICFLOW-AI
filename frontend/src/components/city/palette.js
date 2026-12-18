/* Colours and shading shared by the city drawings. */

export const ROUTE_COLORS = {
  active: '#1f6fe0',
  review: '#d18b0b',
  resolved: '#1f9d57',
  idle: '#b6c2d0',
}

export const MARKER_COLORS = {
  processing: '#3b82f6',
  review: '#e0a019',
  info: '#e0a019',
  assigned: '#1f6fe0',
  progress: '#0f9488',
  resolved: '#22a35f',
  closed: '#94a3b8',
}

function channels(color) {
  if (color.startsWith('#')) {
    const value = Number.parseInt(color.slice(1), 16)
    return [(value >> 16) & 255, (value >> 8) & 255, value & 255]
  }
  // Accepts the "rgb(r g b)" strings this function returns, so shades can be chained.
  return color
    .match(/\d+(\.\d+)?/g)
    .slice(0, 3)
    .map(Number)
}

/** Lightens (amount > 0) or darkens (amount < 0) a #rrggbb or rgb() colour. */
export function shade(color, amount) {
  const [r, g, b] = channels(color).map((c) => {
    const next = amount < 0 ? c * (1 + amount) : c + (255 - c) * amount
    return Math.round(Math.max(0, Math.min(255, next)))
  })
  return `rgb(${r} ${g} ${b})`
}

export const WALL = { top: '#ffffff', left: '#f2f5f9', right: '#dde4ed', line: '#c9d3df' }
