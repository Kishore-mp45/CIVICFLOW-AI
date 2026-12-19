import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { fetchCurrentUser } from './auth'
import { apiClient } from './client'

const originalAdapter = apiClient.defaults.adapter

function clearCookies() {
  document.cookie.split('; ').forEach((cookie) => {
    document.cookie = `${cookie.split('=')[0]}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`
  })
}

/** Replaces the network and records each request. */
function fakeServer(data) {
  const seen = []
  apiClient.defaults.adapter = async (config) => {
    seen.push(config)
    return { data, status: 200, statusText: '', headers: {}, config, request: {} }
  }
  return seen
}

beforeEach(clearCookies)
afterEach(() => {
  apiClient.defaults.adapter = originalAdapter
  clearCookies()
})

describe('fetchCurrentUser', () => {
  it('answers "signed out" without a request when there is no session cookie', async () => {
    const seen = fakeServer({})

    await expect(fetchCurrentUser()).rejects.toMatchObject({ status: 401 })
    expect(seen).toHaveLength(0)
  })

  it('asks the server when the session cookies are present', async () => {
    document.cookie = 'csrf_token=abc; path=/'
    const user = { id: 1, email: 'sample.citizen@example.com', role: 'citizen' }
    const seen = fakeServer(user)

    await expect(fetchCurrentUser()).resolves.toEqual(user)
    expect(seen).toHaveLength(1)
    expect(seen[0].url).toBe('/auth/me')
  })
})
