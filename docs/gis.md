# GIS, Boundaries and Geocoding

This module gives every complaint a validated WGS 84 location, identifies the municipal jurisdiction via PostGIS, searches for nearby complaints, and proxies address search/reverse lookup through a rate-limited backend geocoder.

## Coordinate conventions

- **Database and GeoJSON:** SRID 4326 (`longitude, latitude`).
- **Leaflet / browser APIs:** `(latitude, longitude)`.
- All coordinate bounds validation (`latitude in [-90, 90]`, `longitude in [-180, 180]`) and axis conversions live in `backend/app/support/gis/coordinates.py` and `frontend/src/utils/coordinates.js`.
- LLM outputs never contain or override coordinates.

## Boundaries and jurisdiction lookup

- `backend/scripts/import_boundaries.py` imports a GeoJSON `FeatureCollection` into `administrative_areas` via `backend/app/support/gis/boundaries.py`.
- Incoming `Polygon` geometries are promoted to `MultiPolygon` (SRID 4326) and validated with `ST_IsValid`, `ST_IsEmpty`, and WGS 84 coordinate bounds.
- Overlapping shapes of the same `area_type` (`ST_Dimension(ST_Intersection(a, b)) = 2`) are rejected; shared borders (`ST_Touches`) are allowed.
- `lookup_jurisdiction` (`backend/app/support/gis/jurisdiction.py`) resolves a point to `"found"`, `"outside"`, or `"unclear"`:
  - `"outside"`: no active area covers the point.
  - `"unclear"`: multiple active areas of the same `area_type` cover the point, or a positive GPS `accuracy_m` circle crosses the boundary of the finest matched area.
  - `"found"`: one unambiguous finest area (`ward` > `zone` > `city`, etc.).
- During background complaint processing (`backend/app/processing/pipeline.py`), `complaint.area_id` is saved when jurisdiction status is `"found"`.

Boundary edges are tested as straight lines in longitude and latitude, as GeoJSON defines them (RFC 7946). Area names may repeat under different parents; an import that names an ambiguous parent is refused.

## Choosing the location in the form

- Only an address search, a map tap, the device position or typed coordinates place the pin. Typing an address never does.
- Typed coordinates apply on leaving the field or pressing Enter.
- A looked-up address is replaced when the pin moves; an address the citizen typed is kept.

## Loading areas

A new database has no areas, so every pin reads as outside the service area. For development, `scripts/seed_sample_data.py` loads the fictional areas. Real boundaries (PC-03) are imported with `scripts/import_boundaries.py`.

## Nearby complaint search

- `search_nearby_complaints` (`backend/app/support/gis/nearby.py`) queries `complaints` using `ST_DWithin` and `ST_Distance` on `geography` (meters), backed by the GiST index on `complaints.location`.
- Results split **open** candidates from **closed** matches per conflict `C-04`. Closed means `CLOSED`, `REJECTED`, `DUPLICATE` or `WITHDRAWN`.

## Geocoding provider and terms (AD-07)

- Development uses **OpenStreetMap** map tiles (`VITE_MAP_TILE_URL`) and **Nominatim** (`GEOCODER_BASE_URL=https://nominatim.openstreetmap.org`) through `NominatimGeocoder` (`backend/app/support/gis/geocoder.py`).
- Required attribution: `© OpenStreetMap contributors`.
- Usage safeguards:
  - Backend-only requests with an explicit `User-Agent` (`GEOCODER_USER_AGENT`), timeout (`GEOCODER_TIMEOUT_SECONDS`), at most one request per second (`GEOCODER_MIN_INTERVAL_SECONDS >= 1.0`), and bounded in-memory TTL caching.
  - Only the address query string or `(latitude, longitude)` coordinates are sent to Nominatim — never citizen identity or complaint text.
  - Public OpenStreetMap services are for light development use only; an approved production provider is required before deployment (`AD-07`).
- If the geocoder times out or is unavailable, `/geo/search` and `/geo/reverse` return `504` / `503` without stack traces, and the frontend falls back to manual map pin placement.
