import { useState } from 'react'

import { Reveal } from '@/components/motion/Reveal'

import {
  CATEGORIES,
  CITY_MAP,
  DEMO_CITY_CLUSTERS,
  DEMO_CITY_LINKS,
  DEMO_CITY_MARKERS,
  DEMO_CITY_STREETS,
} from '../content'
import { CategoryGlyph } from '../illustrations/CategoryGlyph'
import { StylizedMap } from '../illustrations/StylizedMap'
import { ConceptBadge } from '../parts/ConceptBadge'
import { PlayInView } from '../parts/PlayInView'
import { SectionHeading } from '../parts/SectionHeading'

// Demonstration reports per category: single markers plus the reports inside each cluster.
const COUNTS = Object.fromEntries(
  Object.keys(CATEGORIES).map((key) => [
    key,
    DEMO_CITY_MARKERS.filter((marker) => marker.category === key).length +
      DEMO_CITY_CLUSTERS.filter((cluster) => cluster.category === key).reduce(
        (sum, cluster) => sum + cluster.count,
        0,
      ),
  ]),
)

/** A small symbol for the legend, drawn the same way as on the map. */
function KeySymbol({ children }) {
  return (
    <svg viewBox="-16 -16 32 32" aria-hidden="true" className="cf-key__symbol">
      {children}
    </svg>
  )
}

/**
 * An illustrated city map: markers by category, numbered clusters, lines between related
 * complaints and rings around problems that keep returning. The legend doubles as a filter.
 * The real, live map is the Leaflet map inside the portal; this public page does not load tiles.
 */
export function CityMapDemo() {
  const [hidden, setHidden] = useState(() => new Set())
  const shown = (item) => !hidden.has(item.category)
  const markers = DEMO_CITY_MARKERS.filter(shown)
  const clusters = DEMO_CITY_CLUSTERS.filter(shown)

  function toggle(category) {
    setHidden((current) => {
      const next = new Set(current)
      if (next.has(category)) next.delete(category)
      else next.add(category)
      return next
    })
  }

  return (
    <section aria-labelledby="map-title" className="cf-section">
      <div className="cf-container">
        <Reveal>
          <SectionHeading
            id="map-title"
            eyebrow={CITY_MAP.eyebrow}
            title={
              <>
                {CITY_MAP.title} <span className="cf-muted">{CITY_MAP.mutedTitle}</span>
              </>
            }
          >
            {CITY_MAP.lead}
          </SectionHeading>
        </Reveal>

        <PlayInView className="cf-citymap">
          <div className="cf-citymap__frame">
            <ConceptBadge className="cf-citymap__badge" />
            <svg viewBox="0 0 1000 560" role="img" aria-label={CITY_MAP.illustrationLabel}>
              <StylizedMap
                streets={DEMO_CITY_STREETS}
                markers={markers}
                clusters={clusters}
                links={DEMO_CITY_LINKS}
                streetsStart={0}
                markersStart={500}
                markerStagger={90}
                clustersStart={1700}
                linksStart={2000}
                linkStagger={300}
              />
            </svg>
          </div>

          <div className="cf-citymap__side">
            <div role="group" aria-label={CITY_MAP.legendLabel} className="cf-filter">
              <p className="cf-eyebrow">{CITY_MAP.legendLabel}</p>
              {Object.entries(CATEGORIES).map(([key, category]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={!hidden.has(key)}
                  className="cf-filter__chip"
                  onClick={() => toggle(key)}
                >
                  <KeySymbol>
                    <CategoryGlyph category={key} size={9} />
                  </KeySymbol>
                  {/* Spaces as text nodes between the parts, so the name reads "Pothole 10
                      reports". The grid ignores them for layout. */}
                  <span className="cf-filter__label">{category.label}</span>{' '}
                  <span className="cf-filter__count">
                    {COUNTS[key]} <span className="sr-only">reports</span>
                  </span>
                </button>
              ))}
            </div>

            <ul className="cf-key" aria-label="Map key">
              <li>
                <KeySymbol>
                  <circle r="12" fill="#5a6b78" className="cf-cluster" />
                  <text
                    className="cf-cluster__count"
                    textAnchor="middle"
                    dominantBaseline="central"
                  >
                    3
                  </text>
                </KeySymbol>
                {CITY_MAP.keyItems.cluster}
              </li>
              <li>
                <KeySymbol>
                  <path d="M-12 6 Q0 -12 12 6" className="cf-link cf-key__link" />
                </KeySymbol>
                {CITY_MAP.keyItems.link}
              </li>
              <li>
                <KeySymbol>
                  <circle r="12" className="cf-marker-recurring" />
                  <circle r="5" fill="#1d4ed8" />
                </KeySymbol>
                {CITY_MAP.keyItems.recurring}
              </li>
            </ul>
          </div>
        </PlayInView>
      </div>
    </section>
  )
}
