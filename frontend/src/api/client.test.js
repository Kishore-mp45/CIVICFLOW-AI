import { AxiosError } from 'axios'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient, setUnauthorizedHandler } from './client'
import { ApiError } from './errors'

const originalAdapter = apiClient.defaults.adapter

/** Replaces the network. `respond(config)` returns { status, data } or throws. */
function fakeServer(respond) {
  const seen = []
  apiClient.defaults.adapter = async (config) => {
    seen.push(config)
    const { status = 200, data = {} } = respond(config)
    const response = { data, status, statusText: '', headers: {}, config, request: {} }
    if (status >= 200 && status < 300) return response
    throw new AxiosError('failed', 'ERR_BAD_REQUEST', config, {}, response)
  }
  return seen
}

function clearCookies() {
  document.cookie.split('; ').forEach((cookie) => {
    document.cookie = `${cookie.split('=')[0]}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/`
  })
}

beforeEach(clearCookies)
afterEach(() => {
  apiClient.defaults.adapter = originalAdapter
  setUnauthorizedHandler(null)
  clearCookies()
})

describe('client setup', () => {
  it('sends cookies and uses the versioned API path', () => {
    expect(apiClient.defaults.withCredentials).toBe(true)
    expect(apiClient.defaults.baseURL).toBe('/api/v1')
  })
})

describe('CSRF header', () => {
  it('is not sent on reads', async () => {
    document.cookie = 'csrf_token=abc123; path=/'
    const seen = fakeServer(() => ({}))
    await apiClient.get('/complaints')
    expect(seen[0].headers.get('X-CSRF-Token')).toBeFalsy()
  })

  it.each(['post', 'put', 'patch', 'delete'])('is sent on %s requests', async (method) => {
    document.cookie = 'csrf_token=abc123; path=/'
    const seen = fakeServer(() => ({}))
    await apiClient[method]('/complaints/1')
    expect(seen[0].headers.get('X-CSRF-Token')).toBe('abc123')
  })

  it('is left out when there is no CSRF cookie', async () => {
    const seen = fakeServer(() => ({}))
    await apiClient.post('/complaints')
    expect(seen[0].headers.get('X-CSRF-Token')).toBeFalsy()
  })
})

describe('error conversion', () => {
  it('turns the backend error format into an ApiError', async () => {
    fakeServer(() => ({
      status: 422,
      data: {
        code: 'validation_error',
        message: 'Some details need fixing.',
        fields: { email: 'This email is already registered.' },
        request_id: 'req-42',
      },
    }))
    const error = await apiClient.post('/auth/register').catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 422,
      code: 'validation_error',
      message: 'Some details need fixing.',
      fields: { email: 'This email is already registered.' },
      requestId: 'req-42',
    })
  })

  it('also accepts field errors as a list', async () => {
    fakeServer(() => ({
      status: 422,
      data: {
        code: 'validation_error',
        message: 'Fix the form.',
        fields: [{ field: 'code', message: 'Wrong code.' }],
      },
    }))
    const error = await apiClient.post('/x').catch((e) => e)
    expect(error.fields).toEqual({ code: 'Wrong code.' })
  })

  it('uses a plain message when the server sends no body', async () => {
    fakeServer(() => ({ status: 500, data: '<html>oops</html>' }))
    const error = await apiClient.get('/x').catch((e) => e)
    expect(error.status).toBe(500)
    expect(error.code).toBe('http_500')
    expect(error.message).toBe('Something went wrong. Please try again.')
  })

  it('reports an unreachable server', async () => {
    apiClient.defaults.adapter = async (config) => {
      throw new AxiosError('Network Error', 'ERR_NETWORK', config, {})
    }
    const error = await apiClient.get('/x').catch((e) => e)
    expect(error.code).toBe('network_error')
    expect(error.message).toMatch(/could not be reached/i)
  })

  it('reports a timeout', async () => {
    apiClient.defaults.adapter = async (config) => {
      throw new AxiosError('timeout', 'ECONNABORTED', config, {})
    }
    const error = await apiClient.get('/x').catch((e) => e)
    expect(error.code).toBe('timeout')
  })
})

describe('expired sessions', () => {
  it('calls the handler on a 401', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    fakeServer(() => ({ status: 401, data: { code: 'not_authenticated', message: 'Sign in.' } }))
    await apiClient.get('/complaints').catch(() => {})
    expect(handler).toHaveBeenCalledTimes(1)
    expect(handler.mock.calls[0][0]).toBeInstanceOf(ApiError)
  })

  it('does not call the handler when the request expects a 401', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    fakeServer(() => ({ status: 401, data: {} }))
    await apiClient.post('/auth/login', {}, { skipUnauthorizedHandler: true }).catch(() => {})
    expect(handler).not.toHaveBeenCalled()
  })

  it('does not call the handler for other errors', async () => {
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    fakeServer(() => ({ status: 403, data: {} }))
    await apiClient.get('/admin').catch(() => {})
    expect(handler).not.toHaveBeenCalled()
  })
})
