/**
 * The same stretch of road, before and after a pothole repair, in an 800 x 500 scene seen from
 * a little above. `state` is 'before' or 'after'. Use inside an `<svg viewBox="0 0 800 500">`.
 * The two states line up exactly, so one can be laid over the other for a comparison.
 *
 * Decorative shapes only; the caller gives the `<svg>` its accessible name.
 */

// Lane dashes down the middle, growing towards the viewer: [top, bottom] in scene units.
const DASHES = [
  [14, 44],
  [80, 124],
  [172, 232],
  [292, 372],
  [440, 500],
]
const halfWidth = (y) => 2.5 + y * 0.012

function laneDash([top, bottom]) {
  const a = halfWidth(top)
  const b = halfWidth(bottom)
  return `M${400 - a} ${top} L${400 + a} ${top} L${400 + b} ${bottom} L${400 - b} ${bottom} Z`
}

// Paving joints on the footpaths either side.
const KERB_JOINTS = [40, 110, 190, 280, 380, 480]

function Road() {
  return (
    <>
      <rect width="800" height="500" className="cf-road-verge" />
      {KERB_JOINTS.map((y) => (
        <path
          key={y}
          d={`M0 ${y} L${240 - y * 0.46} ${y} M${560 + y * 0.46} ${y} L800 ${y}`}
          className="cf-road-joint"
        />
      ))}
      <path d="M250 0 H550 L790 500 H10 Z" className="cf-road-asphalt" />
      <path d="M250 0 L10 500 M550 0 L790 500" className="cf-road-kerb" />
      {/* Fine grain in the asphalt */}
      <path
        d="M300 60 h3 M470 90 h3 M350 150 h4 M520 210 h4 M220 260 h4 M610 300 h5 M180 420 h5 M650 460 h5 M480 430 h4 M560 380 h4"
        className="cf-road-grain"
      />
    </>
  )
}

function LanePaint({ fresh }) {
  return (
    <g className={fresh ? 'cf-road-paint' : 'cf-road-paint cf-road-paint--worn'}>
      {DASHES.map((dash) => (
        <path key={dash[0]} d={laneDash(dash)} />
      ))}
    </g>
  )
}

// The damage sits under the comparison's starting divide (x = 400), so the first view shows half
// of the hole and half of the patch. Both are drawn around x = 330 and shifted into place.
const DAMAGE_SHIFT = 'translate(70 0)'

function Pothole() {
  return (
    <g transform={DAMAGE_SHIFT}>
      {/* Cracks running out from the hole */}
      <path
        d="M402 344 l26 9 l15 -9 M394 320 l20 -17 l21 3 M262 336 l-30 -7 l-12 11 M300 380 l-9 25 l8 15"
        className="cf-pothole-crack"
      />
      {/* Broken edge: the asphalt has gone and the base shows */}
      <path
        d="M262 330 L276 312 L298 306 L322 300 L350 303 L372 309 L392 318 L404 334 L401 352 L388 368 L364 378 L334 383 L304 380 L280 371 L264 356 Z"
        className="cf-pothole-edge"
      />
      <path
        d="M280 332 L296 318 L322 313 L350 316 L374 324 L388 338 L384 354 L366 366 L338 371 L308 368 L288 358 L278 345 Z"
        className="cf-pothole-hole"
      />
      {/* Shadow under the far edge, seen from above */}
      <path
        d="M284 334 L298 322 L324 317 L352 320 L372 328 L380 338 L360 332 L330 328 L302 330 Z"
        className="cf-pothole-shadow"
      />
      {/* Rain water sitting in the bottom */}
      <path
        d="M300 352 L318 344 L346 343 L366 350 L356 360 L330 364 L308 361 Z"
        className="cf-pothole-water"
      />
      <path d="M320 350 h20" className="cf-pothole-glint" />
      {/* Loose pieces thrown out by traffic */}
      <path
        d="M412 362 l9 -3 l5 6 l-8 4 Z M250 318 l7 -4 l5 5 l-7 4 Z M422 330 l7 -2 l3 5 l-7 2 Z M286 392 l6 -2 l4 4 l-6 3 Z"
        className="cf-pothole-chunk"
      />
    </g>
  )
}

function Patch() {
  return (
    <g transform={DAMAGE_SHIFT}>
      <path d="M244 296 L418 288 L428 396 L240 402 Z" className="cf-patch" />
      <path d="M256 306 L408 300 L416 386 L252 391 Z" className="cf-patch-seam" />
    </g>
  )
}

export function RoadScene({ state = 'before' }) {
  const after = state === 'after'
  return (
    <g aria-hidden="true">
      <Road />
      {/* Before: the hole has eaten into the old paint. After: fresh paint over the patch. */}
      {after ? <Patch /> : <LanePaint fresh={false} />}
      {after ? <LanePaint fresh /> : <Pothole />}
    </g>
  )
}
