import { CATEGORIES } from '../content'

const hexagon = (r) =>
  Array.from({ length: 6 }, (_, i) => {
    const angle = (Math.PI / 3) * i - Math.PI / 2
    return `${(Math.cos(angle) * r).toFixed(1)},${(Math.sin(angle) * r).toFixed(1)}`
  }).join(' ')

/**
 * A map marker for one complaint category, centred on (0, 0). Every category has its own shape
 * and colour, and an ivory outline so it reads on any background. Use inside an `<svg>`.
 */
export function CategoryGlyph({ category, size = 11 }) {
  const { shape, color } = CATEGORIES[category] ?? CATEGORIES.pothole
  const r = size
  const common = { fill: color, className: 'cf-glyph' }

  switch (shape) {
    case 'square':
      return <rect x={-r} y={-r} width={r * 2} height={r * 2} rx={2.5} {...common} />
    case 'diamond':
      return (
        <polygon points={`0,${-r * 1.25} ${r * 1.25},0 0,${r * 1.25} ${-r * 1.25},0`} {...common} />
      )
    case 'triangle':
      return (
        <polygon
          points={`0,${-r * 1.2} ${r * 1.1},${r * 0.85} ${-r * 1.1},${r * 0.85}`}
          {...common}
        />
      )
    case 'hexagon':
      return <polygon points={hexagon(r * 1.15)} {...common} />
    default:
      return <circle r={r} {...common} />
  }
}
