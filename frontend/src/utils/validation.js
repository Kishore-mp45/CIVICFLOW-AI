/**
 * Quick checks that give users feedback before a request is sent.
 * The server always validates again and has the final say.
 */

/** [Proposed] minimum length. The real password rules are set by the backend (task P3-T07). */
export const PASSWORD_MIN_LENGTH = 8

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** `missingMessage` lets a page that asks for someone else's address say so. */
export function validateEmail(value, missingMessage = 'Enter your email address.') {
  const email = value.trim()
  if (!email) return missingMessage
  if (!EMAIL_PATTERN.test(email)) return 'Enter a valid email address, such as name@example.com.'
  return null
}

export function validateRequired(value, message) {
  return value.trim() ? null : message
}

export function validateLoginPassword(value) {
  return value ? null : 'Enter your password.'
}

export function validateNewPassword(value) {
  if (!value) return 'Choose a password.'
  if (value.length < PASSWORD_MIN_LENGTH) {
    return `Use at least ${PASSWORD_MIN_LENGTH} characters.`
  }
  return null
}

export function validatePasswordConfirmation(password, confirmation) {
  if (!confirmation) return 'Type the password again to confirm it.'
  if (password !== confirmation) return 'The two passwords do not match.'
  return null
}

/** Drops empty results, so an empty object means the form is valid. */
export function collectErrors(checks) {
  return Object.fromEntries(Object.entries(checks).filter(([, message]) => message))
}

/** Keeps only the server's field messages for fields this form actually has. */
export function pickFieldErrors(apiError, fieldNames) {
  return Object.fromEntries(
    Object.entries(apiError?.fields ?? {}).filter(([name]) => fieldNames.includes(name)),
  )
}
