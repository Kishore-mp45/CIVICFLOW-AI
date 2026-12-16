import { apiClient } from './client'

/** Search for addresses or landmarks via the backend geocoder. */
export async function searchAddress(query, { limit = 5 } = {}) {
  const { data } = await apiClient.get('/geo/search', {
    params: { q: query, limit },
  })
  return data
}

/** Look up a human-readable address for a map coordinate. */
export async function reverseGeocode(latitude, longitude) {
  const { data } = await apiClient.get('/geo/reverse', {
    params: { lat: latitude, lon: longitude },
  })
  return data
}

/** Check whether a pin falls inside a supported administrative boundary. */
export async function checkJurisdiction(latitude, longitude, accuracyM = null) {
  const params = { lat: latitude, lon: longitude }
  if (accuracyM !== null && accuracyM !== undefined) {
    params.accuracy_m = accuracyM
  }
  const { data } = await apiClient.get('/geo/jurisdiction', { params })
  return data
}
