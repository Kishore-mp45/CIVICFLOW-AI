/**
 * An original civic building: a stepped portico with six columns under a pediment, a domed
 * central tower behind it, and two lower wings with arched windows. The pediment carries a plain
 * rosette, deliberately not a state emblem.
 *
 * Local coordinate space: about 440 x 430, ground line at y = 380, centred on x = 220. Place it in
 * a parent `<svg>` with a translating `<g>`, and render `MunicipalBuildingDefs` once in `<defs>`.
 *
 * Each part is sketched as an outline (`cf-in-draw`) and its fill fades in just behind it, so the
 * building reads as drawn, then built. `start` (ms) is when the sketch begins; the sequence lasts
 * about 1.3 seconds. The finished state is the default, so without animation it is simply there.
 */

const rect = (x, y, w, h) => `M${x} ${y} h${w} v${h} h${-w} Z`
const arch = (x, w, top, bottom, rise) =>
  `M${x} ${bottom} V${top} Q${x + w / 2} ${top - rise} ${x + w} ${top} V${bottom} Z`

/** A fill that fades in behind an outline that draws itself. */
function Part({
  d,
  outline = d,
  start,
  drawFor = 420,
  fill = 'cf-building-fill',
  fillAfter = 180,
  fillFor = 380,
  lineClass = 'cf-building-line',
}) {
  return (
    <>
      {fill ? (
        <path
          d={d}
          className={`${fill} cf-in-fade`}
          style={{ '--cf-s': `${start + fillAfter}ms`, '--cf-d': `${fillFor}ms` }}
        />
      ) : null}
      <path
        d={outline}
        pathLength="1"
        className={`${lineClass} cf-in-draw`}
        style={{ '--cf-s': `${start}ms`, '--cf-d': `${drawFor}ms` }}
      />
    </>
  )
}

// Six evenly spaced columns between x = 112 and x = 328.
const COLUMN_WIDTH = 12
const COLUMN_XS = Array.from({ length: 6 }, (_, i) => 112 + i * ((328 - 112 - COLUMN_WIDTH) / 5))

// Three arched windows in each wing.
const windowXs = (x0, x1, width = 18) => {
  const gap = (x1 - x0 - width * 3) / 4
  return Array.from({ length: 3 }, (_, i) => x0 + gap + i * (width + gap))
}
const WINGS = [
  { x: 10, windows: windowXs(10, 104) },
  { x: 336, windows: windowXs(336, 430) },
]

// Short diagonal strokes shading the right side of the tower drum.
const TOWER_HATCH = Array.from({ length: 7 }, (_, i) => ({ x: 228, y: 30 + i * 9 }))

export function MunicipalBuilding({ start = 0 }) {
  const t = (offset) => start + offset

  return (
    <g aria-hidden="true" mask="url(#cf-building-mask)">
      {/* Tower and dome first, so the pediment sits in front of the tower's base */}
      <Part d={rect(190, 20, 60, 76)} start={t(0)} drawFor={520} />
      <Part
        d="M186 20 C186 -8 204 -22 220 -24 C236 -22 254 -8 254 20 Z"
        start={t(120)}
        drawFor={480}
        fill="cf-building-fill-strong"
      />
      <Part
        d="M220 -24 V-48 M216.5 -52 a3.5 3.5 0 1 0 7 0 a3.5 3.5 0 1 0 -7 0"
        start={t(380)}
        drawFor={260}
        fill={null}
      />
      <Part d={rect(182, 14, 76, 6)} start={t(200)} drawFor={260} fill="cf-building-fill-strong" />
      {TOWER_HATCH.map(({ x, y }, i) => (
        <path
          key={`hatch-${y}`}
          d={`M${x} ${y} l14 14`}
          pathLength="1"
          className="cf-building-hatch cf-in-draw"
          style={{ '--cf-s': `${t(560 + i * 30)}ms`, '--cf-d': '240ms' }}
        />
      ))}

      {/* Wings: wall, roof and three arched windows each */}
      {WINGS.map((wing, w) => (
        <g key={wing.x}>
          <Part
            d={`${rect(wing.x, 286, 94, 94)} M${wing.x} 286 L${wing.x + 18} 266 H${wing.x + 76} L${wing.x + 94} 286 Z`}
            start={t(160 + w * 40)}
            drawFor={560}
          />
          <path
            d={`M${wing.x} 362 h94`}
            pathLength="1"
            className="cf-building-line cf-in-draw"
            style={{ '--cf-s': `${t(520)}ms`, '--cf-d': '300ms' }}
          />
          {wing.windows.map((x, i) => (
            <Part
              key={x}
              d={arch(x, 18, 314, 356, 13)}
              start={t(460 + i * 70)}
              drawFor={300}
              fill="cf-building-window"
              fillAfter={120}
              fillFor={260}
              lineClass="cf-building-window-line"
            />
          ))}
        </g>
      ))}

      {/* Steps */}
      <Part d={rect(60, 352, 320, 28)} start={t(0)} />
      <Part d={rect(80, 324, 280, 28)} start={t(60)} />
      <Part d={rect(100, 296, 240, 28)} start={t(120)} fill="cf-building-fill-strong" />

      {/* Columns, each with a simple base and capital */}
      {COLUMN_XS.map((x, i) => (
        <Part
          key={x}
          d={`${rect(x, 156, COLUMN_WIDTH, 140)} ${rect(x - 3, 150, COLUMN_WIDTH + 6, 6)} ${rect(x - 3, 290, COLUMN_WIDTH + 6, 6)}`}
          start={t(260 + i * 45)}
          drawFor={360}
          fillAfter={140}
          fillFor={300}
        />
      ))}

      {/* Entablature */}
      <Part
        d={rect(96, 136, 248, 14)}
        start={t(600)}
        drawFor={340}
        fill="cf-building-fill-strong"
      />

      {/* Pediment and its rosette */}
      <Part
        d="M220 70 L88 136 H352 Z"
        start={t(660)}
        drawFor={440}
        fill="cf-building-fill-strong"
      />
      <g className="cf-in-scale" style={{ '--cf-s': `${t(1000)}ms`, '--cf-d': '360ms' }}>
        <circle cx="220" cy="112" r="10" className="cf-building-ornament" />
        {Array.from({ length: 8 }, (_, i) => {
          const angle = (Math.PI / 4) * i
          return (
            <line
              key={`ray-${i}`}
              x1={(220 + Math.cos(angle) * 13).toFixed(1)}
              y1={(112 + Math.sin(angle) * 13).toFixed(1)}
              x2={(220 + Math.cos(angle) * 17).toFixed(1)}
              y2={(112 + Math.sin(angle) * 17).toFixed(1)}
              className="cf-building-ornament"
            />
          )
        })}
      </g>
    </g>
  )
}

/**
 * The mask that fades the base of the building into the page, as in the reference image. Only
 * the building fades; anything drawn behind it is untouched. Render once inside `<defs>`.
 */
export function MunicipalBuildingDefs() {
  return (
    <>
      <linearGradient
        id="cf-building-fade"
        gradientUnits="userSpaceOnUse"
        x1="0"
        y1="346"
        x2="0"
        y2="394"
      >
        <stop offset="0" stopColor="#ffffff" />
        <stop offset="1" stopColor="#000000" />
      </linearGradient>
      <mask
        id="cf-building-mask"
        maskUnits="userSpaceOnUse"
        x="-40"
        y="-80"
        width="520"
        height="500"
      >
        <rect x="-40" y="-80" width="520" height="500" fill="url(#cf-building-fade)" />
      </mask>
    </>
  )
}
