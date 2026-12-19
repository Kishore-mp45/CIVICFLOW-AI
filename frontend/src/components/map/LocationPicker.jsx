import 'leaflet/dist/leaflet.css'
import { AlertTriangleIcon, LocateFixedIcon, MapPinCheckIcon, SearchIcon } from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { CircleMarker, MapContainer, TileLayer, useMap, useMapEvents } from 'react-leaflet'

import { checkJurisdiction, reverseGeocode, searchAddress } from '@/api/geo'
import { TextField } from '@/components/common/TextField'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Field, FieldLabel } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { defaultCenter, fromLeaflet, isValidPosition, toLeaflet } from '@/utils/coordinates'

const TILE_URL =
  import.meta.env.VITE_MAP_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const ATTRIBUTION = import.meta.env.VITE_MAP_ATTRIBUTION || '&copy; OpenStreetMap contributors'

const SOURCE_LABELS = {
  geocoded: 'Address search',
  device: 'Device GPS',
  map_pin: 'Map pin',
}

function ClickToPlace({ onPick }) {
  useMapEvents({ click: (event) => onPick(fromLeaflet(event.latlng), 'map_pin') })
  return null
}

function MapRecenter({ latitude, longitude }) {
  const map = useMap()
  useEffect(() => {
    map.setView([latitude, longitude])
  }, [map, latitude, longitude])
  return null
}

/**
 * Lets the citizen mark where the problem is: search an address, tap the map, use the phone's
 * location, or type the coordinates. Shows a final pin confirmation summary and a non-blocking
 * warning when the pin falls outside the supported boundary.
 * `value` is { latitude, longitude, source, accuracy, addressText } or null.
 */
function coordinateProblem(text, limit, name) {
  if (!text) return undefined
  const number = Number(text)
  if (!Number.isFinite(number)) return `Enter the ${name} as a number, for example 12.97.`
  if (Math.abs(number) > limit) {
    return `Enter a ${name} between -${limit} and ${limit}. The pin has not moved.`
  }
  return undefined
}

export function LocationPicker({ value, onChange, error }) {
  const searchInputId = useId()
  const errorId = useId()
  const [locating, setLocating] = useState(false)
  const [notice, setNotice] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [searching, setSearching] = useState(false)
  const [searchResults, setSearchResults] = useState(null)
  const [searchAttribution, setSearchAttribution] = useState('')
  const [searchError, setSearchError] = useState(null)
  const [jurisdiction, setJurisdiction] = useState(null)
  // Text typed before there is a pin, and coordinates still being typed. Neither places a pin.
  const [draftAddress, setDraftAddress] = useState('')
  const [draftCoords, setDraftCoords] = useState({})
  const [coordErrors, setCoordErrors] = useState({})
  // True when the address came from the geocoder, so it must be replaced if the pin moves.
  const autoAddressRef = useRef(false)

  const latestValueRef = useRef(value)
  useEffect(() => {
    latestValueRef.current = value
  }, [value])

  const center = value ?? defaultCenter()
  const hasValidPosition = Boolean(value && isValidPosition(value))
  const positionKey = hasValidPosition
    ? `${value.latitude},${value.longitude},${value.accuracy}`
    : null
  // Never show the answer for a previous pin while the new one is being checked.
  const activeJurisdiction =
    positionKey && jurisdiction?.key === positionKey ? jurisdiction.result : null

  useEffect(() => {
    if (!hasValidPosition) return
    let cancelled = false
    checkJurisdiction(value.latitude, value.longitude, value.accuracy)
      .then((res) => {
        if (!cancelled) setJurisdiction({ key: positionKey, result: res ?? null })
      })
      .catch(() => {
        if (!cancelled) setJurisdiction(null)
      })
    return () => {
      cancelled = true
    }
  }, [positionKey, hasValidPosition, value?.latitude, value?.longitude, value?.accuracy])

  function pick(position, source, accuracy = null, foundAddress = '') {
    setNotice(null)
    setDraftCoords({})
    setCoordErrors({})
    const current = latestValueRef.current
    const typedAddress = autoAddressRef.current ? '' : (current?.addressText ?? draftAddress)
    const addressText = typedAddress || foundAddress
    autoAddressRef.current = !typedAddress && Boolean(foundAddress)
    const next = {
      latitude: position.latitude,
      longitude: position.longitude,
      source,
      accuracy,
      addressText,
    }
    latestValueRef.current = next
    onChange(next)

    if (!addressText) {
      reverseGeocode(position.latitude, position.longitude)
        .then((res) => {
          const displayName = res?.result?.display_name
          const current = latestValueRef.current
          if (
            displayName &&
            current &&
            current.latitude === position.latitude &&
            current.longitude === position.longitude &&
            !current.addressText
          ) {
            autoAddressRef.current = true
            onChange({ ...current, addressText: displayName })
          }
        })
        .catch(() => {})
    }
  }

  async function handleSearch() {
    const query = searchQuery.trim()
    if (!query) return
    setSearching(true)
    setSearchError(null)
    try {
      const data = await searchAddress(query, { limit: 5 })
      setSearchResults(data?.results ?? [])
      setSearchAttribution(data?.attribution ?? '')
    } catch {
      setSearchError(
        'Address search is currently unavailable. You can still tap the map or enter coordinates.',
      )
      setSearchResults(null)
    } finally {
      setSearching(false)
    }
  }

  function selectSearchResult(result) {
    setSearchResults(null)
    pick(
      { latitude: result.latitude, longitude: result.longitude },
      'geocoded',
      null,
      result.display_name,
    )
  }

  function useMyLocation() {
    if (!navigator.geolocation) {
      setNotice('This device cannot share its location. Tap the map instead.')
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setLocating(false)
        pick({ latitude: coords.latitude, longitude: coords.longitude }, 'device', coords.accuracy)
      },
      () => {
        setLocating(false)
        setNotice('Location was not shared. Tap the map to place the pin instead.')
      },
      { enableHighAccuracy: true, timeout: 15000 },
    )
  }

  function coordinateText(field) {
    return draftCoords[field] ?? (value ? String(value[field]) : '')
  }

  // Applied when the person leaves the field or presses Enter, so "12." can still be typed.
  // A value that cannot be a place is explained, never silently ignored.
  function commitCoordinates() {
    const latitude = coordinateText('latitude').trim()
    const longitude = coordinateText('longitude').trim()
    const found = {
      latitude: coordinateProblem(latitude, 90, 'latitude'),
      longitude: coordinateProblem(longitude, 180, 'longitude'),
    }
    setCoordErrors(found)
    if (found.latitude || found.longitude || !latitude || !longitude) return
    const next = { latitude: Number(latitude), longitude: Number(longitude) }
    if (!isValidPosition(next)) return
    if (value && next.latitude === value.latitude && next.longitude === value.longitude) return
    pick(next, 'map_pin')
  }

  function changeCoordinate(field, text) {
    setDraftCoords({ ...draftCoords, [field]: text })
    setCoordErrors((current) => ({ ...current, [field]: undefined }))
  }

  function commitOnEnter(event) {
    if (event.key !== 'Enter') return
    event.preventDefault()
    commitCoordinates()
  }

  function handleAddressChange(text) {
    autoAddressRef.current = false
    if (value) onChange({ ...value, addressText: text })
    else setDraftAddress(text)
  }

  return (
    <fieldset className="flex flex-col gap-3">
      <legend className="text-sm font-medium">Where is the problem?</legend>
      <p className="text-sm text-muted-foreground">
        Search for an address, tap the map to place the pin, or use your current location. Check the
        pin before you send.
      </p>

      {error ? (
        <p id={errorId} role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}

      <Field>
        <FieldLabel htmlFor={searchInputId}>Search address or landmark</FieldLabel>
        <div className="flex gap-2">
          <Input
            id={searchInputId}
            type="search"
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? errorId : undefined}
            value={searchQuery}
            placeholder="e.g. Main Market Road"
            onChange={(event) => setSearchQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter') {
                event.preventDefault()
                handleSearch()
              }
            }}
          />
          <Button
            type="button"
            variant="outline"
            onClick={handleSearch}
            disabled={searching || !searchQuery.trim()}
          >
            <SearchIcon aria-hidden="true" data-icon="inline-start" />
            {searching ? 'Searching…' : 'Search'}
          </Button>
        </div>
      </Field>

      {searchError ? (
        <p role="status" className="text-sm text-muted-foreground">
          {searchError}
        </p>
      ) : null}

      {searchResults !== null ? (
        searchResults.length > 0 ? (
          <div className="flex flex-col gap-1.5 rounded-lg border bg-card p-2">
            <ul className="flex flex-col gap-1" aria-label="Address search results">
              {searchResults.map((result, index) => (
                <li key={`${result.latitude}-${result.longitude}-${index}`}>
                  <button
                    type="button"
                    onClick={() => selectSearchResult(result)}
                    className="w-full rounded-md px-2.5 py-1.5 text-left text-sm hover:bg-accent hover:text-accent-foreground"
                  >
                    {result.display_name}
                  </button>
                </li>
              ))}
            </ul>
            <p className="px-2.5 text-xs text-muted-foreground">
              {searchAttribution || '© OpenStreetMap contributors'}
            </p>
          </div>
        ) : (
          <p role="status" className="text-sm text-muted-foreground">
            No matching places found. Try another search or tap the map.
          </p>
        )
      ) : null}

      <div className="h-72 overflow-hidden rounded-lg border" data-testid="map">
        <MapContainer
          center={toLeaflet(center)}
          zoom={value ? 17 : 13}
          className="size-full"
          key={value ? 'placed' : 'empty'}
        >
          <TileLayer url={TILE_URL} attribution={ATTRIBUTION} />
          <MapRecenter latitude={center.latitude} longitude={center.longitude} />
          <ClickToPlace onPick={pick} />
          {value ? (
            <CircleMarker
              center={toLeaflet(value)}
              radius={10}
              pathOptions={{ color: 'var(--primary)', fillOpacity: 0.7 }}
            />
          ) : null}
        </MapContainer>
      </div>

      <div>
        <Button type="button" variant="outline" onClick={useMyLocation} disabled={locating}>
          <LocateFixedIcon aria-hidden="true" data-icon="inline-start" />
          {locating ? 'Finding your location…' : 'Use my current location'}
        </Button>
      </div>

      {notice ? <p className="text-sm text-muted-foreground">{notice}</p> : null}

      <div className="grid grid-cols-2 gap-3">
        <TextField
          label="Latitude"
          name="latitude"
          inputMode="decimal"
          value={coordinateText('latitude')}
          error={coordErrors.latitude}
          onChange={(event) => changeCoordinate('latitude', event.target.value)}
          onBlur={commitCoordinates}
          onKeyDown={commitOnEnter}
        />
        <TextField
          label="Longitude"
          name="longitude"
          inputMode="decimal"
          value={coordinateText('longitude')}
          error={coordErrors.longitude}
          onChange={(event) => changeCoordinate('longitude', event.target.value)}
          onBlur={commitCoordinates}
          onKeyDown={commitOnEnter}
        />
      </div>

      <TextField
        label="Address or landmark (optional)"
        name="address_text"
        value={value ? value.addressText : draftAddress}
        onChange={(event) => handleAddressChange(event.target.value)}
      />

      {activeJurisdiction?.status === 'outside' || activeJurisdiction?.status === 'unclear' ? (
        <Alert variant="warning">
          <AlertTriangleIcon aria-hidden="true" />
          <AlertTitle>
            {activeJurisdiction.status === 'outside'
              ? 'Pin is outside the service area'
              : 'Boundary is unclear'}
          </AlertTitle>
          {/* The server's own message is written for staff, so citizens get plain words. */}
          <AlertDescription>
            {activeJurisdiction.status === 'outside'
              ? 'This location appears to be outside the supported boundary. You can still submit your complaint.'
              : 'We could not confirm the exact boundary for this pin. You can still submit your complaint.'}
          </AlertDescription>
        </Alert>
      ) : null}

      {value ? (
        <div
          className="flex flex-col gap-1 rounded-lg border bg-card p-3 text-sm"
          role="status"
          aria-label="Final pin confirmation"
        >
          <p className="flex items-center gap-1.5 font-medium">
            <MapPinCheckIcon className="size-4" aria-hidden="true" />
            Final pin confirmation
          </p>
          <p className="text-muted-foreground">
            Coordinates: {value.latitude.toFixed(5)}, {value.longitude.toFixed(5)}
          </p>
          <p className="text-muted-foreground">
            Source: {SOURCE_LABELS[value.source] ?? 'Map pin'}
            {value.accuracy != null ? ` (±${Math.round(value.accuracy)} m)` : ''}
          </p>
          {value.addressText ? (
            <p className="text-muted-foreground">Address: {value.addressText}</p>
          ) : null}
          {activeJurisdiction?.status === 'found' && activeJurisdiction.area_name ? (
            <p className="text-muted-foreground">Area: {activeJurisdiction.area_name}</p>
          ) : null}
        </div>
      ) : null}
    </fieldset>
  )
}
