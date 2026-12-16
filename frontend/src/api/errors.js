/**
 * Every failed API call becomes an ApiError, so pages deal with one shape.
 * The backend error format is: { code, message, fields, request_id }.
 */

const GENERIC_MESSAGE = 'Something went wrong. Please try again.'
const NETWORK_MESSAGE = 'The server could not be reached. Check your connection and try again.'
const TIMEOUT_MESSAGE = 'The server took too long to respond. Please try again.'

export class ApiError extends Error {
  constructor({
    status = 0,
    code = 'unknown_error',
    message = GENERIC_MESSAGE,
    fields = {},
    requestId = null,
  } = {}) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.fields = fields
    this.requestId = requestId
  }
}

/** Accepts { field: "message" } or [{ field, message }] and returns { field: "message" }. */
function normalizeFields(raw) {
  if (!raw) return {}
  if (Array.isArray(raw)) {
    return Object.fromEntries(
      raw
        .filter((item) => item && item.field && item.message)
        .map((item) => [String(item.field), String(item.message)]),
    )
  }
  if (typeof raw === 'object') {
    return Object.fromEntries(
      Object.entries(raw)
        .filter(([, value]) => typeof value === 'string' && value)
        .map(([key, value]) => [key, value]),
    )
  }
  return {}
}

export function toApiError(error) {
  if (error instanceof ApiError) return error

  if (error?.response) {
    const { status, data } = error.response
    const body = data && typeof data === 'object' ? data : {}
    return new ApiError({
      status,
      code: typeof body.code === 'string' ? body.code : `http_${status}`,
      message: typeof body.message === 'string' && body.message ? body.message : GENERIC_MESSAGE,
      fields: normalizeFields(body.fields),
      requestId: typeof body.request_id === 'string' ? body.request_id : null,
    })
  }

  if (error?.code === 'ECONNABORTED' || error?.code === 'ETIMEDOUT') {
    return new ApiError({ code: 'timeout', message: TIMEOUT_MESSAGE })
  }

  if (error?.request) {
    return new ApiError({ code: 'network_error', message: NETWORK_MESSAGE })
  }

  return new ApiError()
}
