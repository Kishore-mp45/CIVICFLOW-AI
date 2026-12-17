import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import * as api from '@/api/complaints'
import { ApiError } from '@/api/errors'
import * as geoApi from '@/api/geo'
import { fromLeaflet, isValidPosition, toLeaflet } from '@/utils/coordinates'
import { checkFiles } from '@/utils/uploadLimits'

import ComplaintDetailPage from './ComplaintDetailPage'
import NewComplaintPage from './NewComplaintPage'

let mapClickHandler = null

vi.mock('react-leaflet', () => ({
  MapContainer: ({ children }) => <div data-testid="leaflet-map">{children}</div>,
  TileLayer: () => null,
  CircleMarker: ({ center }) => <div data-testid="map-pin" data-center={JSON.stringify(center)} />,
  useMap: () => ({ setView: vi.fn() }),
  useMapEvents: (handlers) => {
    mapClickHandler = handlers.click
    return null
  },
}))

vi.mock('@/api/geo', () => ({
  searchAddress: vi.fn(),
  reverseGeocode: vi.fn(),
  checkJurisdiction: vi.fn(),
}))

vi.mock('@/api/complaints', () => ({
  fetchCategories: vi.fn(),
  submitComplaint: vi.fn(),
  getComplaint: vi.fn(),
  getTimeline: vi.fn(),
  withdrawComplaint: vi.fn(),
  listComplaints: vi.fn(),
  fileUrl: (id) => `/api/v1/files/${id}`,
}))

// The real map needs a browser. A stand-in with one button is enough to test the form.
vi.mock('@/components/map/LocationPicker', () => ({
  LocationPicker: ({ onChange, error }) => (
    <div>
      <button
        type="button"
        onClick={() =>
          onChange({
            latitude: 20.15,
            longitude: 78.05,
            source: 'map_pin',
            accuracy: null,
            addressText: 'Market Road',
          })
        }
      >
        Place pin
      </button>
      {error ? <p role="alert">{error}</p> : null}
    </div>
  ),
}))

const { LocationPicker: RealLocationPicker } = await vi.importActual(
  '@/components/map/LocationPicker',
)

const file = (name, size = 1000) => new File([new Uint8Array(size)], name)

describe('upload checks', () => {
  it('accepts supported files and refuses the rest with a reason', () => {
    expect(checkFiles([file('a.jpg'), file('b.pdf')])).toBeNull()
    expect(checkFiles([file('virus.exe')])).toMatch(/not a supported file/)
    expect(checkFiles(Array.from({ length: 6 }, (_, i) => file(`${i}.jpg`)))).toMatch(
      /at most 5 photos/,
    )
    expect(checkFiles([file('big.jpg', 11 * 1024 * 1024)])).toMatch(/larger than 10 MB/)
  })
})

describe('coordinates', () => {
  it('keeps latitude and longitude in the right order for Leaflet', () => {
    expect(toLeaflet({ latitude: 20, longitude: 78 })).toEqual([20, 78])
    expect(fromLeaflet({ lat: 20, lng: 78 })).toEqual({ latitude: 20, longitude: 78 })
    expect(isValidPosition({ latitude: 95, longitude: 0 })).toBe(false)
  })
})

describe('report a problem form', () => {
  beforeEach(() => {
    vi.resetAllMocks()
    api.fetchCategories.mockResolvedValue([{ id: 1, name: 'Pothole' }])
  })

  const renderForm = () =>
    render(
      <MemoryRouter initialEntries={['/citizen/new']}>
        <Routes>
          <Route path="/citizen/new" element={<NewComplaintPage />} />
          <Route path="/citizen/complaints/:id" element={<p>detail page</p>} />
        </Routes>
      </MemoryRouter>,
    )

  it('asks for a description and a location before sending anything', async () => {
    renderForm()
    await userEvent.click(screen.getByRole('button', { name: /send complaint/i }))
    expect(await screen.findByText(/describe the problem/i)).toBeInTheDocument()
    expect(screen.getByText(/place the pin on the map/i)).toBeInTheDocument()
    expect(api.submitComplaint).not.toHaveBeenCalled()
  })

  it('sends the complaint and opens its page', async () => {
    api.submitComplaint.mockResolvedValue({ id: 7 })
    renderForm()
    await userEvent.type(
      screen.getByLabelText(/what is the problem/i),
      'Big pothole near the market',
    )
    await userEvent.click(screen.getByRole('checkbox', { name: /i agree/i }))
    await userEvent.click(screen.getByRole('button', { name: 'Place pin' }))
    await userEvent.click(screen.getByRole('button', { name: /send complaint/i }))

    expect(await screen.findByText('detail page')).toBeInTheDocument()
    const [payload, key] = api.submitComplaint.mock.calls[0]
    expect(payload.fields).toMatchObject({
      description: 'Big pothole near the market',
      privacy_consent: 'true',
      latitude: 20.15,
      longitude: 78.05,
      location_source: 'map_pin',
      address_text: 'Market Road',
    })
    expect(key).toMatch(/^[0-9a-f-]{36}$/)
  })

  it('has separate inputs for photos, documents and the recording', async () => {
    renderForm()
    expect(screen.getByLabelText(/photos of the problem/i)).toHaveAttribute(
      'accept',
      '.jpg,.jpeg,.png,.webp',
    )
    const documents = screen.getByLabelText(/supporting documents/i)
    expect(documents).toHaveAttribute('accept', '.pdf,.docx,.txt,.md')
    await userEvent.upload(documents, new File(['x'], 'note.txt', { type: 'text/plain' }))
    expect(screen.getByText('note.txt')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Remove note.txt' }))
    expect(screen.queryByText('note.txt')).toBeNull()
  })

  it('records from the microphone and sends the recording', async () => {
    const stopTrack = vi.fn()
    class FakeRecorder {
      static isTypeSupported = () => true
      state = 'inactive'
      start() {
        this.state = 'recording'
      }
      stop() {
        this.state = 'inactive'
        this.ondataavailable({ data: new Blob(['sound']) })
        this.onstop()
      }
    }
    // jsdom cannot make playback links for files.
    vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:recording')
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    vi.stubGlobal('MediaRecorder', FakeRecorder)
    vi.stubGlobal('navigator', {
      mediaDevices: {
        getUserMedia: vi.fn().mockResolvedValue({ getTracks: () => [{ stop: stopTrack }] }),
      },
    })
    api.submitComplaint.mockResolvedValue({ id: 9 })
    renderForm()

    fireEvent.click(screen.getByRole('button', { name: 'Record now' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Stop recording' }))
    expect(screen.getByText(/^voice-.*\.webm$/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Record now' })).toBeDisabled()
    expect(stopTrack).toHaveBeenCalled()

    fireEvent.click(screen.getByRole('checkbox', { name: /i agree/i }))
    fireEvent.click(screen.getByRole('button', { name: 'Place pin' }))
    fireEvent.click(screen.getByRole('button', { name: /send complaint/i }))
    expect(await screen.findByText('detail page')).toBeInTheDocument()
    expect(api.submitComplaint.mock.calls[0][0].files[0].type).toBe('audio/webm')
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('shows the server message and retries with the same key', async () => {
    api.submitComplaint
      .mockRejectedValueOnce(
        new ApiError({ status: 422, fields: { files: 'x.jpg is empty.' }, message: 'Fix.' }),
      )
      .mockResolvedValueOnce({ id: 8 })
    renderForm()
    await userEvent.type(screen.getByLabelText(/what is the problem/i), 'Leak')
    await userEvent.click(screen.getByRole('checkbox', { name: /i agree/i }))
    await userEvent.click(screen.getByRole('button', { name: 'Place pin' }))
    await userEvent.click(screen.getByRole('button', { name: /send complaint/i }))
    expect(await screen.findByText('x.jpg is empty.')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /send complaint/i }))
    await screen.findByText('detail page')
    const keys = api.submitComplaint.mock.calls.map((call) => call[1])
    expect(keys[0]).toBe(keys[1])
  })
})

describe('complaint page', () => {
  const base = {
    id: 3,
    reference: 'CF-000003',
    status: 'ASSIGNED',
    description: 'Leak',
    category: null,
    latitude: 20.1,
    longitude: 78.1,
    files: [],
    address_text: null,
  }
  const open = (complaint) => {
    api.getComplaint.mockResolvedValue(complaint)
    api.getTimeline.mockResolvedValue([
      { id: 1, message: 'Your complaint was received.', created_at: '2026-12-16T10:00:00Z' },
    ])
    return render(
      <MemoryRouter initialEntries={['/citizen/complaints/3']}>
        <Routes>
          <Route path="/citizen/complaints/:id" element={<ComplaintDetailPage />} />
        </Routes>
      </MemoryRouter>,
    )
  }

  beforeEach(() => vi.resetAllMocks())

  it('shows the progress, and no withdraw button once work is assigned', async () => {
    open(base)
    expect(await screen.findByText('Your complaint was received.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /withdraw/i })).toBeNull()
  })

  it('lets the citizen withdraw an early complaint after confirming', async () => {
    api.withdrawComplaint.mockResolvedValue({})
    open({ ...base, status: 'NEEDS_INFO' })
    await userEvent.click(await screen.findByRole('button', { name: /withdraw this complaint/i }))
    await userEvent.click(screen.getByRole('button', { name: 'Withdraw' }))
    await waitFor(() => expect(api.withdrawComplaint).toHaveBeenCalledWith('3'))
  })
})

describe('location picker', () => {
  function ControlledPicker({ onSubmit = vi.fn() }) {
    const [location, setLocation] = useState(null)
    return (
      <form
        onSubmit={(event) => {
          event.preventDefault()
          onSubmit(location)
        }}
      >
        <RealLocationPicker value={location} onChange={setLocation} />
        <button type="submit">Submit test</button>
      </form>
    )
  }

  beforeEach(() => {
    vi.resetAllMocks()
    mapClickHandler = null
    geoApi.reverseGeocode.mockResolvedValue({ result: null, attribution: '' })
    geoApi.checkJurisdiction.mockResolvedValue({
      status: 'found',
      area_id: 1,
      area_name: 'Ward 4',
      area_type: 'ward',
      message: null,
    })
  })

  it('searches addresses, selects a result as geocoded, and switches to map_pin on map click', async () => {
    geoApi.searchAddress.mockResolvedValue({
      results: [
        { display_name: 'Main Market Road, Ward 4', latitude: 20.12345, longitude: 78.54321 },
      ],
      attribution: '© OpenStreetMap contributors',
    })

    render(<ControlledPicker />)
    await userEvent.type(screen.getByLabelText(/search address or landmark/i), 'Main Market')
    await userEvent.click(screen.getByRole('button', { name: /^search$/i }))

    expect(geoApi.searchAddress).toHaveBeenCalledWith('Main Market', { limit: 5 })
    expect(await screen.findByText('Main Market Road, Ward 4')).toBeInTheDocument()
    expect(screen.getByText('© OpenStreetMap contributors')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Main Market Road, Ward 4' }))

    const confirmation = await screen.findByRole('status', { name: /final pin confirmation/i })
    expect(confirmation).toHaveTextContent('20.12345, 78.54321')
    expect(confirmation).toHaveTextContent('Source: Address search')
    expect(confirmation).toHaveTextContent('Address: Main Market Road, Ward 4')
    expect(screen.getByLabelText(/^address or landmark/i)).toHaveValue('Main Market Road, Ward 4')

    await act(async () => {
      mapClickHandler({ latlng: { lat: 20.2, lng: 78.6 } })
    })

    expect(confirmation).toHaveTextContent('20.20000, 78.60000')
    expect(confirmation).toHaveTextContent('Source: Map pin')
  })

  it('falls back to map pin when the geocoder is unavailable', async () => {
    geoApi.searchAddress.mockRejectedValue(new Error('timeout'))

    render(<ControlledPicker />)
    await userEvent.type(screen.getByLabelText(/search address or landmark/i), 'Main Market')
    await userEvent.click(screen.getByRole('button', { name: /^search$/i }))

    expect(await screen.findByText(/address search is currently unavailable/i)).toBeInTheDocument()

    await act(async () => {
      mapClickHandler({ latlng: { lat: 20.15, lng: 78.05 } })
    })

    const confirmation = await screen.findByRole('status', { name: /final pin confirmation/i })
    expect(confirmation).toHaveTextContent('20.15000, 78.05000')
    expect(confirmation).toHaveTextContent('Source: Map pin')
  })

  it('warns when the pin is outside the boundary without blocking submission', async () => {
    geoApi.checkJurisdiction.mockResolvedValue({
      status: 'outside',
      area_id: null,
      area_name: null,
      area_type: null,
      message: 'This pin is outside the city boundary.',
    })
    const onSubmit = vi.fn()

    render(<ControlledPicker onSubmit={onSubmit} />)
    await act(async () => {
      mapClickHandler({ latlng: { lat: 20.99, lng: 78.99 } })
    })

    expect(await screen.findByText('Pin is outside the service area')).toBeInTheDocument()
    expect(screen.getByText('This pin is outside the city boundary.')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Submit test' }))
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        latitude: 20.99,
        longitude: 78.99,
        source: 'map_pin',
      }),
    )
  })

  it('never invents a pin from a typed address, and accepts typed decimal coordinates', async () => {
    const onSubmit = vi.fn()
    render(<ControlledPicker onSubmit={onSubmit} />)

    await userEvent.type(screen.getByLabelText(/^address or landmark/i), 'Near the bus stand')
    await userEvent.click(screen.getByRole('button', { name: 'Submit test' }))
    expect(onSubmit).toHaveBeenLastCalledWith(null)

    await userEvent.type(screen.getByLabelText('Latitude'), '20.15')
    await userEvent.type(screen.getByLabelText('Longitude'), '78.05')
    await userEvent.click(screen.getByRole('button', { name: 'Submit test' }))
    expect(onSubmit).toHaveBeenLastCalledWith(
      expect.objectContaining({
        latitude: 20.15,
        longitude: 78.05,
        addressText: 'Near the bus stand',
      }),
    )
  })

  it('replaces a looked-up address when the pin moves', async () => {
    geoApi.reverseGeocode
      .mockResolvedValueOnce({ result: { display_name: 'First Street' } })
      .mockResolvedValueOnce({ result: { display_name: 'Second Street' } })
    render(<ControlledPicker />)
    const address = screen.getByLabelText(/^address or landmark/i)

    await act(async () => mapClickHandler({ latlng: { lat: 20.1, lng: 78.1 } }))
    await waitFor(() => expect(address).toHaveValue('First Street'))
    await act(async () => mapClickHandler({ latlng: { lat: 20.2, lng: 78.2 } }))
    await waitFor(() => expect(address).toHaveValue('Second Street'))
  })

  it('records device source and accuracy from geolocation', async () => {
    const getCurrentPosition = vi.fn((success) => {
      success({ coords: { latitude: 20.111, longitude: 78.222, accuracy: 14.6 } })
    })
    Object.defineProperty(navigator, 'geolocation', {
      configurable: true,
      value: { getCurrentPosition },
    })
    const onSubmit = vi.fn()

    render(<ControlledPicker onSubmit={onSubmit} />)
    await userEvent.click(screen.getByRole('button', { name: /use my current location/i }))

    const confirmation = await screen.findByRole('status', { name: /final pin confirmation/i })
    expect(confirmation).toHaveTextContent('Source: Device GPS (±15 m)')

    await userEvent.click(screen.getByRole('button', { name: 'Submit test' }))
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        latitude: 20.111,
        longitude: 78.222,
        source: 'device',
        accuracy: 14.6,
      }),
    )
  })
})
