import { priorityLabel } from '@/utils/priority'
import 'leaflet/dist/leaflet.css'
import { MapPinIcon, RefreshCwIcon, RotateCcwIcon } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet'
import { Link, useLocation } from 'react-router-dom'

import { getComplaintMapGeoJson } from '@/api/analytics'
import { fetchCategories } from '@/api/complaints'
import { SelectField } from '@/components/common/SelectField'
import { StatusBadge } from '@/components/common/StatusBadge'
import { TextField } from '@/components/common/TextField'
import { EmptyState, ErrorState, LoadingState } from '@/components/common/states'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { usePageTitle } from '@/hooks/usePageTitle'
import { defaultCenter, isValidPosition, toLeaflet } from '@/utils/coordinates'
import { formatDateTime } from '@/utils/format'
import { COMPLAINT_STATUSES, describeStatus } from '@/utils/status'

const TILE_URL =
  import.meta.env.VITE_MAP_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png'
const ATTRIBUTION = import.meta.env.VITE_MAP_ATTRIBUTION || '&copy; OpenStreetMap contributors'

const PRIORITY_STYLES = {
  critical: {
    label: priorityLabel('critical'),
    color: 'var(--map-critical)',
    fillColor: 'var(--map-critical)',
  },
  high: { label: priorityLabel('high'), color: 'var(--map-high)', fillColor: 'var(--map-high)' },
  medium: {
    label: priorityLabel('medium'),
    color: 'var(--map-medium)',
    fillColor: 'var(--map-medium)',
  },
  low: { label: priorityLabel('low'), color: 'var(--map-low)', fillColor: 'var(--map-low)' },
  unset: { label: 'Unset', color: 'var(--map-unset)', fillColor: 'var(--map-unset)' },
}

const PRIORITY_OPTIONS = [
  { value: 'ALL', label: 'All priorities' },
  { value: 'critical', label: priorityLabel('critical') },
  { value: 'high', label: priorityLabel('high') },
  { value: 'medium', label: priorityLabel('medium') },
  { value: 'low', label: priorityLabel('low') },
]

const STATUS_OPTIONS = [
  { value: 'ALL', label: 'All statuses' },
  ...Object.entries(COMPLAINT_STATUSES).map(([value, meta]) => ({
    value,
    label: meta.label,
  })),
]

function portalBackTarget(pathname) {
  if (pathname.startsWith('/officer')) return { to: '/officer', label: 'Back to officer portal' }
  if (pathname.startsWith('/staff')) return { to: '/staff', label: 'Back to staff portal' }
  return { to: '/admin', label: 'Back to administration' }
}

function formatPriority(level) {
  if (!level) return 'Unset'
  return priorityLabel(level)
}

function extractPoint(feature) {
  const coords = feature?.geometry?.coordinates
  if (!Array.isArray(coords) || coords.length < 2) return null
  const position = { longitude: Number(coords[0]), latitude: Number(coords[1]) }
  return isValidPosition(position) ? position : null
}

function FitMapToFeatures({ points }) {
  const map = useMap()

  useEffect(() => {
    if (points.length === 0) return
    // No animation: leaving or reloading the page during a zoom animation made Leaflet throw
    // (`_leaflet_pos` of a removed map).
    try {
      if (points.length === 1) {
        map.setView(toLeaflet(points[0]), 14, { animate: false })
        return
      }
      map.fitBounds(
        points.map((pt) => toLeaflet(pt)),
        { padding: [32, 32], maxZoom: 15, animate: false },
      )
    } catch {
      // Ignore viewport updates in non-layout test environments.
    }
  }, [map, points])

  return null
}

export default function ComplaintMapPage() {
  usePageTitle('Complaint map')
  const { pathname } = useLocation()
  const backTarget = portalBackTarget(pathname)

  const [status, setStatus] = useState('ALL')
  const [categoryId, setCategoryId] = useState('ALL')
  const [priorityLevel, setPriorityLevel] = useState('ALL')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const [refreshTick, setRefreshTick] = useState(0)

  const [categories, setCategories] = useState([])
  const [result, setResult] = useState({ key: null, data: null, error: null })

  useEffect(() => {
    let active = true
    fetchCategories()
      .then((items) => {
        if (active && Array.isArray(items)) setCategories(items)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [])

  const requestKey = `${status}:${categoryId}:${priorityLevel}:${dateFrom}:${dateTo}:${refreshTick}`
  // ISO dates compare correctly as text. A typed date can get past the min and max hints.
  const datesInvalid = Boolean(dateFrom && dateTo && dateFrom > dateTo)

  useEffect(() => {
    if (datesInvalid) return undefined
    let active = true
    getComplaintMapGeoJson({
      status: status !== 'ALL' ? status : undefined,
      categoryId: categoryId !== 'ALL' ? Number(categoryId) : undefined,
      priorityLevel: priorityLevel !== 'ALL' ? priorityLevel : undefined,
      dateFrom: dateFrom || undefined,
      dateTo: dateTo || undefined,
      limit: 500,
    })
      .then((data) => {
        if (active) setResult({ key: requestKey, data, error: null })
      })
      .catch((error) => {
        if (active) setResult({ key: requestKey, data: null, error })
      })
    return () => {
      active = false
    }
  }, [status, categoryId, priorityLevel, dateFrom, dateTo, requestKey, datesInvalid])

  const current = !datesInvalid && result.key === requestKey
  const loading = !datesInvalid && !current
  const data = current ? result.data : null
  const error = current ? result.error : null

  const categoryOptions = useMemo(
    () => [
      { value: 'ALL', label: 'All categories' },
      ...categories.map((cat) => ({ value: String(cat.id), label: cat.name })),
    ],
    [categories],
  )

  const mappedFeatures = useMemo(() => {
    const raw = data?.features ?? []
    return raw
      .map((feature) => {
        const position = extractPoint(feature)
        if (!position) return null
        return {
          feature,
          position,
          props: feature.properties ?? {},
        }
      })
      .filter(Boolean)
  }, [data])

  const points = useMemo(() => mappedFeatures.map((item) => item.position), [mappedFeatures])
  const center = defaultCenter()
  const hasFilters =
    status !== 'ALL' ||
    categoryId !== 'ALL' ||
    priorityLevel !== 'ALL' ||
    Boolean(dateFrom || dateTo)

  function resetFilters() {
    setStatus('ALL')
    setCategoryId('ALL')
    setPriorityLevel('ALL')
    setDateFrom('')
    setDateTo('')
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <Link to={backTarget.to} className="text-sm text-primary underline underline-offset-4">
            {backTarget.label}
          </Link>
          <h1 className="mt-2 text-2xl">Complaint map</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Geographic overview of complaints within your access scope. Citizen personal details are
            never shown on the map.
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => setRefreshTick((tick) => tick + 1)}
        >
          <RefreshCwIcon aria-hidden="true" data-icon="inline-start" />
          Refresh
        </Button>
      </div>

      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-base">Map filters</CardTitle>
          <CardDescription>
            Filter mapped complaints by lifecycle status, category, or priority level.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <SelectField
              label="Status"
              value={status}
              onValueChange={setStatus}
              options={STATUS_OPTIONS}
            />
            <SelectField
              label="Category"
              value={categoryId}
              onValueChange={setCategoryId}
              options={categoryOptions}
            />
            <SelectField
              label="Priority"
              value={priorityLevel}
              onValueChange={setPriorityLevel}
              options={PRIORITY_OPTIONS}
            />
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <TextField
              label="Reported from"
              type="date"
              value={dateFrom}
              max={dateTo || undefined}
              onChange={(event) => setDateFrom(event.target.value)}
            />
            <TextField
              label="Reported to"
              type="date"
              value={dateTo}
              min={dateFrom || undefined}
              onChange={(event) => setDateTo(event.target.value)}
              error={
                datesInvalid ? 'The end date must be the same as or after the start date.' : null
              }
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground">
              <span className="font-medium text-foreground">Priority legend:</span>
              {Object.entries(PRIORITY_STYLES).map(([key, style]) => (
                <span key={key} className="inline-flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className="inline-block size-3 rounded-full border"
                    style={{ backgroundColor: style.fillColor, borderColor: style.color }}
                  />
                  {style.label}
                </span>
              ))}
            </div>
            <div className="flex items-center gap-2">
              {data ? (
                <Badge variant="secondary">
                  <MapPinIcon aria-hidden="true" data-icon="inline-start" />
                  {mappedFeatures.length}{' '}
                  {mappedFeatures.length === 1 ? 'complaint mapped' : 'complaints mapped'}
                </Badge>
              ) : null}
              {hasFilters ? (
                <Button type="button" variant="outline" size="sm" onClick={resetFilters}>
                  <RotateCcwIcon aria-hidden="true" data-icon="inline-start" />
                  Reset filters
                </Button>
              ) : null}
            </div>
          </div>
        </CardContent>
      </Card>

      {datesInvalid ? (
        <EmptyState
          title="Check the dates"
          description="Reported from is after Reported to, so no complaints can match. Change one of the dates to see the map."
        />
      ) : error ? (
        <ErrorState
          error={error}
          title="Complaint map could not be loaded"
          onRetry={() => setRefreshTick((tick) => tick + 1)}
        />
      ) : loading && !data ? (
        <LoadingState label="Loading complaint map" />
      ) : (
        <>
          <div
            className="h-[28rem] overflow-hidden rounded-lg border bg-card"
            data-testid="complaint-map"
          >
            <MapContainer center={toLeaflet(center)} zoom={12} className="size-full">
              <TileLayer url={TILE_URL} attribution={ATTRIBUTION} />
              <FitMapToFeatures points={points} />
              {mappedFeatures.map(({ feature, position, props }) => {
                const style = PRIORITY_STYLES[props.priority_level] ?? PRIORITY_STYLES.unset
                const statusInfo = describeStatus(props.status)
                return (
                  <CircleMarker
                    key={feature.id ?? props.id ?? props.reference}
                    center={toLeaflet(position)}
                    radius={8}
                    pathOptions={{
                      color: style.color,
                      fillColor: style.fillColor,
                      fillOpacity: 0.78,
                      weight: 2,
                    }}
                  >
                    <Popup>
                      <div className="flex min-w-48 flex-col gap-1.5 text-sm">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold">
                            {props.reference || `Complaint #${props.id}`}
                          </span>
                          <StatusBadge status={props.status} />
                        </div>
                        <dl className="flex flex-col gap-0.5 text-xs">
                          <div>
                            <dt className="inline font-medium">Status: </dt>
                            <dd className="inline">{statusInfo.label}</dd>
                          </div>
                          <div>
                            <dt className="inline font-medium">Category: </dt>
                            <dd className="inline">{props.category_name || 'Uncategorized'}</dd>
                          </div>
                          <div>
                            <dt className="inline font-medium">Priority: </dt>
                            <dd className="inline">{formatPriority(props.priority_level)}</dd>
                          </div>
                          <div>
                            <dt className="inline font-medium">Area: </dt>
                            <dd className="inline">{props.area_name || 'Unassigned area'}</dd>
                          </div>
                          {props.created_at ? (
                            <div>
                              <dt className="inline font-medium">Reported: </dt>
                              <dd className="inline">{formatDateTime(props.created_at)}</dd>
                            </div>
                          ) : null}
                        </dl>
                      </div>
                    </Popup>
                  </CircleMarker>
                )
              })}
            </MapContainer>
          </div>

          {data?.truncated ? (
            <p role="status" className="text-sm text-muted-foreground">
              Only the newest {mappedFeatures.length} matching complaints are shown. Narrow the
              filters to see the others.
            </p>
          ) : null}

          {mappedFeatures.length > 0 ? (
            <details className="rounded-lg border bg-card p-3">
              <summary className="min-h-11 cursor-pointer content-center font-medium">
                List the mapped complaints
              </summary>
              <ul className="mt-2 flex flex-col divide-y text-sm">
                {mappedFeatures.map(({ props }) => (
                  <li key={props.id} className="py-2">
                    <span className="font-medium">{props.reference}</span>
                    {` · ${describeStatus(props.status).label}`}
                    {` · ${props.category_name || 'Uncategorized'}`}
                    {` · Priority: ${formatPriority(props.priority_level)}`}
                    {` · ${props.area_name || 'Unassigned area'}`}
                  </li>
                ))}
              </ul>
            </details>
          ) : null}

          {!loading && mappedFeatures.length === 0 ? (
            <EmptyState
              title="No complaints match the current filters"
              description="Try clearing one or more filters to view complaints on the map."
              action={
                hasFilters ? (
                  <Button type="button" variant="outline" onClick={resetFilters}>
                    Reset filters
                  </Button>
                ) : null
              }
            />
          ) : null}
        </>
      )}
    </div>
  )
}
