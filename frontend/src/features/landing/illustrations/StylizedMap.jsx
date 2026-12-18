import { CATEGORIES } from '../content'
import { ConnectorPath } from '../parts/ConnectorPath'

import { CategoryGlyph } from './CategoryGlyph'

/** A gently curved line between two points. */
function curve(a, b) {
  const midX = (a.x + b.x) / 2
  const midY = (a.y + b.y) / 2
  const dx = b.x - a.x
  const dy = b.y - a.y
  const length = Math.hypot(dx, dy) || 1
  const bend = Math.min(60, length * 0.25)
  return `M${a.x} ${a.y} Q${(midX - (dy / length) * bend).toFixed(1)} ${(midY + (dx / length) * bend).toFixed(1)} ${b.x} ${b.y}`
}

const pop = (ms) => ({ '--cf-s': `${ms}ms`, '--cf-d': '520ms' })

/**
 * Streets, complaint markers and the links between related complaints, drawn in sequence.
 * Use inside an `<svg>`. Timings (ms) place it on a timeline; the finished state is the default.
 *
 * markers:  [{ id, category, x, y, pulse?, recurring? }]
 * links:    [[idA, idB], ...]   (links to markers that are not shown are skipped)
 * clusters: [{ id, category, x, y, count }]   numbered bubbles for groups of nearby reports
 * streets:  SVG path data
 */
export function StylizedMap({
  streets,
  markers,
  links = [],
  clusters = [],
  streetsStart = 0,
  markersStart = 200,
  markerStagger = 230,
  linksStart = 1800,
  linkStagger = 500,
  clustersStart = markersStart + markers.length * markerStagger,
}) {
  const byId = new Map(markers.map((marker) => [marker.id, marker]))
  const drawable = links.filter(([from, to]) => byId.has(from) && byId.has(to))

  return (
    <g aria-hidden="true">
      <path
        d={streets}
        pathLength="1"
        className="cf-streets cf-in-draw"
        style={{ '--cf-s': `${streetsStart}ms`, '--cf-d': '1600ms' }}
      />
      {drawable.map(([from, to], index) => (
        <ConnectorPath
          key={`${from}-${to}`}
          d={curve(byId.get(from), byId.get(to))}
          className="cf-link"
          delay={linksStart + index * linkStagger}
          duration={900}
        />
      ))}
      {clusters.map((cluster, index) => (
        <g key={cluster.id} transform={`translate(${cluster.x} ${cluster.y})`}>
          <g className="cf-in-pop" style={pop(clustersStart + index * markerStagger)}>
            <circle
              r={18 + Math.min(cluster.count, 9) * 1.5}
              fill={(CATEGORIES[cluster.category] ?? CATEGORIES.pothole).color}
              className="cf-cluster"
            />
            <text className="cf-cluster__count" textAnchor="middle" dominantBaseline="central">
              {cluster.count}
            </text>
          </g>
        </g>
      ))}
      {markers.map((marker, index) => (
        <g key={marker.id} transform={`translate(${marker.x} ${marker.y})`}>
          <g className="cf-in-pop" style={pop(markersStart + index * markerStagger)}>
            {marker.pulse ? (
              <circle r="14" className="cf-marker-ring cf-ambient-ring" data-cf-ambient />
            ) : null}
            {marker.recurring ? <circle r="21" className="cf-marker-recurring" /> : null}
            <CategoryGlyph category={marker.category} />
          </g>
        </g>
      ))}
    </g>
  )
}
