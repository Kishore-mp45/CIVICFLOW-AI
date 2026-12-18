/**
 * The city around the building, in the hero's 1200 x 750 scene, with the ground line at y = 440.
 *
 * - `CitySkyline`: low buildings far behind, drawn first.
 * - `StreetFurniture`: trees, streetlights, a bus shelter and a few people in front, each fading
 *   in one after another from `start` (ms).
 *
 * Decorative only: hidden from screen readers. The finished state is the default.
 */

// Laid out around a building spanning x 170–575, leaving the top right free for the AI panel.
const SKYLINE = [
  [28, 372, 46, 68],
  [78, 350, 38, 90],
  [120, 386, 44, 54],
  [604, 380, 40, 60],
  [690, 366, 40, 74],
  [734, 344, 30, 96],
]

export function CitySkyline({ start = 0 }) {
  return (
    <g
      aria-hidden="true"
      className="cf-skyline cf-in-fade"
      style={{ '--cf-s': `${start}ms`, '--cf-d': '900ms' }}
    >
      {SKYLINE.map(([x, y, w, h]) => (
        <rect key={x} x={x} y={y} width={w} height={h} rx="1.5" />
      ))}
      {/* Runs past both edges, so it still spans the frame when the scene is shifted. */}
      <path d="M-300 440 H1500" className="cf-ground" />
    </g>
  )
}

function Tree({ x, scale = 1 }) {
  return (
    <g transform={`translate(${x} 440) scale(${scale})`}>
      <path d="M0 0 V-44" className="cf-trunk" />
      <circle cx="0" cy="-70" r="30" className="cf-crown" />
      <circle cx="-22" cy="-52" r="20" className="cf-crown" />
      <circle cx="22" cy="-50" r="22" className="cf-crown" />
    </g>
  )
}

function Streetlight({ x, facing = 1 }) {
  return (
    <g transform={`translate(${x} 440)`}>
      <path d={`M0 0 V-104 Q0 -116 ${12 * facing} -116 H${26 * facing}`} className="cf-pole" />
      <rect x={facing > 0 ? 18 : -34} y="-119" width="16" height="6" rx="3" className="cf-lamp" />
    </g>
  )
}

function BusShelter({ x }) {
  return (
    <g transform={`translate(${x} 440)`}>
      <path d="M-4 -52 H76" className="cf-pole" />
      <path d="M4 0 V-52 M68 0 V-52" className="cf-pole cf-pole--thin" />
      <rect x="10" y="-20" width="52" height="5" rx="1.5" className="cf-lamp" />
      <path d="M90 0 V-46" className="cf-pole cf-pole--thin" />
      <rect x="82" y="-58" width="16" height="14" rx="2" className="cf-sign" />
    </g>
  )
}

function Person({ x, height = 26 }) {
  return (
    <g transform={`translate(${x} 440)`} className="cf-person">
      <circle cx="0" cy={-height} r="4.2" />
      <path
        d={`M-5 0 V${-height + 16} Q-5 ${-height + 6} 0 ${-height + 6} Q5 ${-height + 6} 5 ${-height + 16} V0 Z`}
      />
    </g>
  )
}

const FURNITURE = [
  (key) => <Tree key={key} x={66} scale={0.9} />,
  (key) => <Streetlight key={key} x={150} facing={-1} />,
  (key) => <Tree key={key} x={616} scale={0.85} />,
  (key) => <BusShelter key={key} x={654} />,
  (key) => (
    <g key={key}>
      <Person x={300} />
      <Person x={316} height={24} />
      <Person x={588} />
    </g>
  ),
]

export function StreetFurniture({ start = 0, stagger = 200 }) {
  return (
    <g aria-hidden="true">
      {FURNITURE.map((render, i) => (
        <g
          key={i}
          className="cf-in-rise"
          style={{ '--cf-s': `${start + i * stagger}ms`, '--cf-d': '560ms' }}
        >
          {render(i)}
        </g>
      ))}
    </g>
  )
}
