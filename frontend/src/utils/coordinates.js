/*
 * Leaflet writes a position as latitude then longitude. The database, GeoJSON and PostGIS
 * write longitude then latitude. Every conversion goes through this file, so the order can
 * only ever be mixed up in one place.
 */

export function toLeaflet({ latitude, longitude }) {
  return [latitude, longitude]
}

export function fromLeaflet(latlng) {
  return { latitude: latlng.lat, longitude: latlng.lng }
}

export function isValidPosition({ latitude, longitude }) {
  return (
    Number.isFinite(latitude) &&
    Number.isFinite(longitude) &&
    latitude >= -90 &&
    latitude <= 90 &&
    longitude >= -180 &&
    longitude <= 180
  )
}

/** Where the map opens, from VITE_MAP_CENTER="latitude,longitude". */
export function defaultCenter(raw = import.meta.env.VITE_MAP_CENTER) {
  const [latitude, longitude] = String(raw ?? '')
    .split(',')
    .map(Number)
  const position = { latitude, longitude }
  return isValidPosition(position) ? position : { latitude: 20.1, longitude: 78.1 }
}
