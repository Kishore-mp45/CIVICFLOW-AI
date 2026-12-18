/**
 * Copy and demonstration data for the landing page.
 *
 * Everything under DEMO_* is illustrative. It is drawn to explain the product, is not read from
 * the live system, and is shown with a "Concept Preview" label wherever it appears.
 */

export const HERO = {
  eyebrow: 'Municipal complaints, handled in the open',
  // One entry per visual line of the headline. The muted line is the quieter phrase.
  lines: [
    { text: 'A complaint isn’t resolved' },
    { text: 'until the problem is' },
    { text: 'genuinely fixed.', muted: true },
  ],
  lead: 'CivicFlow brings intelligence, transparency and accountability to civic issue resolution.',
  closing: 'From complaint to verified resolution.',
  illustrationLabel:
    'Illustration: a municipal building above a city map with complaint locations marked. Concept preview.',
  description:
    'Animation, about eleven seconds, with play, pause, replay and a progress slider. A municipal ' +
    'building is drawn, with trees, streetlights and a bus shelter around it. Below it a city map ' +
    'appears, complaint markers of five kinds are placed on it, and related complaints are linked ' +
    'by lines. An AI verification panel then checks location, evidence and possible duplicates, ' +
    'and notes that a person makes the decision. It ends with the line "From complaint to ' +
    'verified resolution." This is an illustrative concept, not live data.',
}

/** Complaint categories. Each has its own shape as well as a colour, so colour is never the only cue. */
export const CATEGORIES = {
  pothole: { label: 'Pothole', shape: 'circle', color: '#1d4ed8' },
  garbage: { label: 'Garbage', shape: 'square', color: '#2f6f73' },
  drainage: { label: 'Drainage', shape: 'diamond', color: '#5a6b78' },
  streetlight: { label: 'Streetlight', shape: 'triangle', color: '#8a4b00' },
  water: { label: 'Water leakage', shape: 'hexagon', color: '#0b1f33' },
}

// The hero scene is 1200 x 750 units: the building stands above the ground line (y = 440) and
// the city map lies below it.
export const DEMO_MARKERS = [
  { id: 'm1', category: 'pothole', x: 262, y: 520, pulse: true },
  { id: 'm2', category: 'pothole', x: 330, y: 640 },
  { id: 'm3', category: 'garbage', x: 880, y: 515 },
  { id: 'm4', category: 'garbage', x: 1010, y: 610 },
  { id: 'm5', category: 'drainage', x: 610, y: 705 },
  { id: 'm6', category: 'streetlight', x: 745, y: 560, pulse: true },
  { id: 'm7', category: 'water', x: 150, y: 690 },
  { id: 'm8', category: 'pothole', x: 470, y: 600 },
]

/** Pairs of related complaints (same kind, close together). */
export const DEMO_LINKS = [
  ['m1', 'm2'],
  ['m2', 'm8'],
  ['m3', 'm4'],
]

/**
 * Stylised streets below the building, as SVG path data. Cross streets get further apart and the
 * long streets fan outwards towards the bottom, which gives the map plane a little perspective.
 */
export const DEMO_STREETS = [
  'M40 476 C400 468 800 484 1160 474',
  'M0 538 C380 530 820 548 1200 536',
  'M0 620 C360 612 840 630 1200 618',
  'M0 724 C340 716 860 734 1200 722',
  'M160 462 L-60 750',
  'M380 462 L250 750',
  'M600 462 L600 750',
  'M820 462 L950 750',
  'M1040 462 L1260 750',
].join(' ')

export const DEMO_VERIFICATION = {
  title: 'AI verification',
  rows: [
    { label: 'Location', value: 'Inside ward boundary', state: 'ok' },
    { label: 'Evidence', value: 'Photo fits the report', state: 'ok', meter: 0.86 },
    { label: 'Duplicates', value: '2 similar reports linked', state: 'attention', meter: 0.4 },
    { label: 'Decision', value: 'Not yet made', state: 'pending' },
  ],
  footer: 'AI prepares the assessment. A person makes the decision.',
}

/* ---------- Ways to report (InputModes) ---------- */

export const INPUT_MODES = {
  eyebrow: 'Report it your way',
  title: 'Tell us in whatever way is easiest',
  // `icon` is looked up in InputModes.jsx.
  items: [
    { icon: 'text', title: 'Write it', text: 'A few lines are enough.' },
    { icon: 'photo', title: 'Photograph it', text: 'Show the pothole, the bin, the leak.' },
    { icon: 'voice', title: 'Say it', text: 'Tamil, English, Hindi, Malayalam or Telugu.' },
    { icon: 'document', title: 'Attach it', text: 'PDF and Word letters are read too.' },
  ],
}

/* ---------- The five agents (WorkflowStory) ---------- */

/**
 * The five agents, in the order they run. These describe the agents as they are built; the
 * number and the responsibilities must not change here without changing the system itself.
 */
export const WORKFLOW = {
  eyebrow: 'How CivicFlow works',
  title: 'Five agents. One accountable path.',
  mutedTitle: 'A person wherever it matters.',
  lead:
    'Every complaint passes through five specialised AI agents, one after another. Each has a ' +
    'single job, its own checks and a fixed format for its answer. When one is unsure, the ' +
    'complaint stops for a member of staff.',
  review: 'Hazards, doubts and low confidence stop for staff review at any step.',
  agents: [
    {
      id: 'complaint',
      name: 'Complaint Agent',
      summary: 'Understands and classifies the citizen complaint.',
      detail:
        'Reads the words, the voice note transcript, the photo description or the letter, and ' +
        'turns them into clear, structured facts.',
      output: 'Category, description, location clues and any safety hazard',
      guardrail: 'Instructions hidden inside a complaint are treated as data and never followed.',
    },
    {
      id: 'verification',
      name: 'Verification Agent',
      summary: 'Examines location and evidence.',
      detail:
        'Checks that the report is complete, that the photo fits it and that the place lies ' +
        'inside the municipal boundary, and looks for reports of the same problem nearby.',
      output: 'Completeness, evidence match, ward and linked duplicates',
      guardrail:
        'Locations come only from the citizen, the device or the address search, checked against ' +
        'the municipal map. The AI never makes up coordinates.',
    },
    {
      id: 'prioritization',
      name: 'Prioritization Agent',
      summary: 'Assesses urgency.',
      detail:
        'Rates the impact factors, such as how severe the problem is, whether a school or ' +
        'hospital is nearby, how many people report it and whether it has come back.',
      output: 'Impact factors, each with its reason',
      guardrail: 'The AI never sets the final score. A fixed, published calculation does.',
    },
    {
      id: 'department',
      name: 'Department Agent',
      summary: 'Identifies the responsible department.',
      detail:
        'Matches the complaint to a department in the municipal records and cites the policy ' +
        'passage that supports the choice.',
      output: 'Department, with the policy it relied on',
      guardrail:
        'Only departments that exist can be chosen. If no policy supports a choice, it says so.',
    },
    {
      id: 'resolution',
      name: 'Resolution Agent',
      summary: 'Supports resolution and work-order processing.',
      detail:
        'Drafts the work order: what needs doing, where, and the details the department and the ' +
        'citizen use to track it.',
      output: 'A work order draft with its tracking details',
      guardrail: 'Every status change follows fixed rules and is recorded with who made it.',
    },
  ],
}

/* ---------- Proof of fix ---------- */

export const PROOF_OF_FIX = {
  eyebrow: 'Proof of fix',
  title: 'Closed is not the same as fixed.',
  lead:
    'When a crew marks a repair as done, the before and after photos can be compared and the ' +
    'evidence weighed for a member of staff. The AI gives an assessment to help a person decide. ' +
    'It is not a verdict.',
  today:
    'Available today: officers close a work order with a note and an optional photo, and ' +
    'citizens can rate the repair or ask for the complaint to be reopened. The photo comparison ' +
    'shown here is a concept.',
  comparisonLabel: 'Before and after comparison',
  before: 'Before',
  after: 'After repair',
  illustrationLabel:
    'Illustration of the same stretch of road: before, with a deep pothole; after, with the hole ' +
    'patched and the lane marking repainted.',
  panel: {
    title: 'AI repair assessment',
    rows: [
      {
        label: 'Visual comparison',
        value: 'Surface change detected',
        state: 'ok',
        meter: 0.82,
      },
      {
        label: 'Repair completeness',
        value: 'Patch covers the damage',
        state: 'ok',
        meter: 0.74,
      },
      {
        label: 'Evidence consistency',
        value: 'Angle differs, place matches',
        state: 'attention',
        meter: 0.55,
      },
      { label: 'Review status', value: 'Awaiting staff review', state: 'pending' },
    ],
    disclaimer: 'AI assessment, not a guarantee.',
    footer: 'A member of staff decides whether the repair is accepted.',
  },
}

/* ---------- Recurrence ---------- */

export const RECURRENCE = {
  eyebrow: 'Recurrence detection',
  title: 'Fixed once.',
  mutedTitle: 'Returned again.',
  titleEnd: 'Detected by CivicFlow.',
  lead:
    'When a new report arrives close to an earlier one of the same kind, the Prioritization ' +
    'agent counts it as a recurrence, records why, and weighs it in the priority. The problem ' +
    'is treated as one that keeps coming back, not as something new.',
  illustrationLabel:
    'Illustration: a pothole reported on a street map, marked as repaired, then reported again at ' +
    'the same place, with a circle showing the distance that counts as the same place.',
  description:
    'Animation, about seven seconds, with play, pause, replay and a progress slider. A pothole ' +
    'is reported on day 1 and repaired on day 6. On day 41 a new pothole report arrives at the ' +
    'same place. The two reports are joined on a timeline and a recurrence alert appears. The ' +
    'days are illustrative.',
  // Demonstration timeline. The days are invented for the illustration.
  events: [
    { id: 'first', day: 'Day 1', title: 'Pothole reported', note: 'Main road, near the bus stop' },
    { id: 'fixed', day: 'Day 6', title: 'Marked as repaired', note: 'Work order closed' },
    { id: 'again', day: 'Day 41', title: 'Reported again', note: 'Same place, same problem' },
  ],
  alert: {
    title: 'Recurrence detected',
    rows: [
      { label: 'Same place', value: 'Within the set distance', state: 'ok' },
      { label: 'Same problem', value: 'Pothole, both reports', state: 'ok' },
      { label: 'Came back', value: '35 days after repair', state: 'attention' },
      { label: 'Effect', value: 'Counted in the priority', state: 'ok' },
    ],
    footer: 'Staff see both reports together when they review the new one.',
  },
}

/* ---------- Demonstration city map (CityMapDemo) ---------- */

export const CITY_MAP = {
  eyebrow: 'The city at a glance',
  title: 'Every report has a place.',
  mutedTitle: 'Patterns become visible.',
  lead:
    'Reports are placed on the municipal map, so staff can see clusters, related complaints and ' +
    'problems that keep returning. Inside the portal this is a live OpenStreetMap map; the view ' +
    'below is an illustration.',
  illustrationLabel:
    'Illustrated city map with complaint markers by category, numbered clusters, lines linking ' +
    'related complaints and rings around recurring problems. Concept preview.',
  legendLabel: 'Show categories',
  keyItems: {
    cluster: 'Cluster of nearby reports',
    link: 'Related complaints',
    recurring: 'Recurring problem',
  },
}

/** The demonstration map is 1000 x 560 units. */
export const DEMO_CITY_STREETS = [
  'M0 90 C250 80 700 100 1000 86',
  'M0 230 C300 240 650 220 1000 236',
  'M0 380 C280 370 720 392 1000 376',
  'M0 500 H1000',
  'M120 0 C130 200 105 380 128 560',
  'M330 0 C320 180 345 400 322 560',
  'M560 0 C575 200 548 360 566 560',
  'M780 0 C770 220 795 380 772 560',
  'M0 560 L420 0',
  'M600 560 C700 400 860 300 1000 150',
].join(' ')

export const DEMO_CITY_MARKERS = [
  { id: 'c1', category: 'pothole', x: 210, y: 95, recurring: true },
  { id: 'c2', category: 'pothole', x: 270, y: 170 },
  { id: 'c3', category: 'pothole', x: 640, y: 380 },
  { id: 'c4', category: 'pothole', x: 880, y: 505 },
  { id: 'c5', category: 'garbage', x: 450, y: 236 },
  { id: 'c6', category: 'garbage', x: 520, y: 300 },
  { id: 'c7', category: 'garbage', x: 90, y: 450 },
  { id: 'c8', category: 'drainage', x: 330, y: 470 },
  { id: 'c9', category: 'drainage', x: 700, y: 140, recurring: true },
  { id: 'c10', category: 'streetlight', x: 905, y: 236 },
  { id: 'c11', category: 'streetlight', x: 160, y: 300 },
  { id: 'c12', category: 'water', x: 770, y: 430 },
  { id: 'c13', category: 'water', x: 460, y: 520 },
]

/** Groups of nearby reports, drawn as numbered bubbles. */
export const DEMO_CITY_CLUSTERS = [
  { id: 'k1', category: 'garbage', x: 610, y: 236, count: 4 },
  { id: 'k2', category: 'pothole', x: 410, y: 380, count: 6 },
  { id: 'k3', category: 'water', x: 860, y: 330, count: 3 },
]

export const DEMO_CITY_LINKS = [
  ['c1', 'c2'],
  ['c5', 'c6'],
  ['c3', 'c4'],
]

/* ---------- Principles and facts ---------- */

export const PRINCIPLES = {
  eyebrow: 'Built for accountability',
  title: 'AI does the paperwork.',
  mutedTitle: 'People make the calls.',
  lead:
    'Five agents read, check, rate, route and draft. Nothing they are unsure about is acted on ' +
    'without a person.',
  // `icon` is looked up in PrinciplesBand.jsx.
  items: [
    {
      icon: 'verify',
      title: 'Verification',
      text: 'Missing details are asked for, and reports of the same problem are linked.',
    },
    {
      icon: 'priority',
      title: 'Fair prioritisation',
      text: 'AI rates the impact factors. A fixed, published calculation gives the score.',
    },
    {
      icon: 'route',
      title: 'Department routing',
      text: 'Only departments that exist can be chosen, with the policy passage cited.',
    },
    {
      icon: 'people',
      title: 'People decide',
      text: 'Hazards, doubts and low confidence always go to a member of staff.',
    },
    {
      icon: 'map',
      title: 'Mapped to your ward',
      text: 'Each report is placed in its area and shown on the municipal map.',
    },
    {
      icon: 'notify',
      title: 'Followed to the end',
      text: 'A timeline and notifications show every change of status.',
    },
  ],
  // Facts about how the product is built, not claims about its results.
  facts: [
    { value: 5, label: 'specialist AI agents' },
    { value: 5, label: 'spoken languages' },
    { value: 4, label: 'roles with separate access' },
    { value: 100, suffix: '%', label: 'of status changes recorded' },
  ],
}

export const CLOSING = {
  title: 'Something broken on your street?',
  lead: 'Create a free citizen account and send your first report.',
  emergency: 'In an emergency, contact the emergency services directly.',
}
