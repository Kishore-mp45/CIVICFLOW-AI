import { describe, expect, it } from 'vitest'

import { validateEmail } from './validation'

describe('validateEmail', () => {
  it('asks for "your" address by default, and lets a page ask for someone else\'s', () => {
    expect(validateEmail('  ')).toBe('Enter your email address.')
    expect(validateEmail('', "Enter the new user's email address.")).toBe(
      "Enter the new user's email address.",
    )
    expect(validateEmail('not-an-email', 'ignored')).toMatch(/valid email address/)
    expect(validateEmail('name@example.com')).toBeNull()
  })
})
