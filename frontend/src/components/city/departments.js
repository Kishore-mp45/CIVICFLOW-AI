/*
 * How a department looks in the city. Departments themselves always come from the backend
 * (CLAUDE.md: never invent departments); this only picks a building style and an accent colour
 * from the name, and falls back to a plain civic building for names it does not recognise.
 */

export const ARCHETYPES = {
  water: { label: 'Water', accent: '#2b8ae6', roof: '#d9ecfd' },
  power: { label: 'Electricity & lighting', accent: '#d99a14', roof: '#fdf0d3' },
  roads: { label: 'Roads', accent: '#4f6b8a', roof: '#e3e9f1' },
  sanitation: { label: 'Sanitation', accent: '#2f9e5b', roof: '#dbf1e3' },
  drainage: { label: 'Drainage', accent: '#14928a', roof: '#d5f1ee' },
  municipal: { label: 'Municipal', accent: '#4a5fd1', roof: '#e2e6fb' },
  services: { label: 'Public services', accent: '#7a5bd0', roof: '#ebe4fb' },
}

const RULES = [
  [/water|supply|pipe/i, 'water'],
  [/electric|power|light|lamp|energy/i, 'power'],
  [/road|pothole|street(?!\s*light)|pavement|traffic/i, 'roads'],
  [/sanita|garbage|waste|clean|solid/i, 'sanitation'],
  [/drain|sewer|storm|flood/i, 'drainage'],
  [/municipal|corporation|council|admin/i, 'municipal'],
]

/** Building style for a department name. */
export function archetypeFor(name = '') {
  for (const [pattern, key] of RULES) {
    if (pattern.test(name)) return key
  }
  return 'services'
}

const SAMPLE = /^\[sample\]\s*/i

/**
 * Sample departments carry a "[SAMPLE] " prefix in development data. The short map label drops
 * it; the department panel shows a "Sample data" tag instead, so it is still clearly labelled.
 */
export function displayDepartmentName(name = '') {
  return name.replace(SAMPLE, '').trim() || name
}

export function isSampleName(name = '') {
  return SAMPLE.test(name)
}
