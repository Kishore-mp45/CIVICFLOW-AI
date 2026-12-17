// The stored levels are critical, high, medium and low. P0 to P3 are how people read them.
const PRIORITY_LABELS = {
  critical: 'P0 · Critical priority',
  high: 'P1 · High priority',
  medium: 'P2 · Medium priority',
  low: 'P3 · Low priority',
}

export function priorityLabel(level) {
  if (!level) return ''
  return PRIORITY_LABELS[level] ?? String(level)
}

/** Names of scoring factors nobody could determine, from a priority assessment. */
export function unknownFactors(assessment) {
  return Object.entries(assessment?.factors ?? {})
    .filter(([, factor]) => factor?.missing)
    .map(([name]) => name)
}

/** Only the factors someone actually rated in the form. */
export function ratedOnly(values) {
  return Object.fromEntries(Object.entries(values).filter(([, value]) => value !== 'unknown'))
}
