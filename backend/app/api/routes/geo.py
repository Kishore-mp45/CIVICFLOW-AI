"""GIS endpoints: address search and reverse geocoding."""

import logging
from functools import lru_cache
from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, Query

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.errors import AppError, ValidationFailedError
from app.schemas.geo import (
    GeoJurisdictionResponse,
    GeoLocationOut,
    GeoReverseResponse,
    GeoSearchResponse,
)
from app.support.gis.coordinates import GeoPoint, InvalidCoordinateError, validate_lat_lon
from app.support.gis.geocoder import (
    NOMINATIM_ATTRIBUTION,
    GeocoderAPI,
    GeocoderError,
    NominatimGeocoder,
)
from app.support.gis.jurisdiction import lookup_jurisdiction

logger = logging.getLogger("app.geo")

router = APIRouter(prefix="/geo", tags=["geo"])


class GeocoderTimeoutError(AppError):
    status_code = 504
    code = "geocoder_timeout"
    default_message = "Address lookup timed out. Please try again."


class GeocoderUnavailableError(AppError):
    status_code = 503
    code = "geocoder_unavailable"
    default_message = "Address lookup is temporarily unavailable. Please try again later."


@lru_cache(maxsize=1)
def _default_geocoder() -> NominatimGeocoder:
    settings = get_settings()
    return NominatimGeocoder(
        base_url=settings.geocoder_base_url,
        timeout_seconds=settings.geocoder_timeout_seconds,
        user_agent=settings.geocoder_user_agent,
        min_interval_seconds=settings.geocoder_min_interval_seconds,
        cache_ttl_seconds=settings.geocoder_cache_ttl_seconds,
        cache_max_entries=settings.geocoder_cache_max_entries,
    )


def get_geocoder() -> GeocoderAPI:
    """Provide the configured geocoder instance."""
    return _default_geocoder()


Geocoder = Annotated[GeocoderAPI, Depends(get_geocoder)]


def _raise_for_geocoder_error(exc: GeocoderError) -> NoReturn:
    logger.warning("geocoder_failed", extra={"kind": exc.kind})
    if exc.kind == "timeout":
        raise GeocoderTimeoutError() from exc
    raise GeocoderUnavailableError() from exc


@router.get("/search", response_model=GeoSearchResponse)
def search_addresses(
    _user: CurrentUser,
    geocoder: Geocoder,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> GeoSearchResponse:
    """Search for matching addresses or places. Requires a signed-in user."""
    cleaned = q.strip()
    if not cleaned:
        raise ValidationFailedError(fields={"q": "Enter an address or place name to search."})

    try:
        matches = geocoder.search(cleaned, limit=limit)
    except GeocoderError as exc:
        _raise_for_geocoder_error(exc)

    attribution = matches[0].attribution if matches else NOMINATIM_ATTRIBUTION
    return GeoSearchResponse(
        results=[
            GeoLocationOut(
                display_name=item.display_name,
                latitude=item.latitude,
                longitude=item.longitude,
            )
            for item in matches
        ],
        attribution=attribution,
    )


@router.get("/reverse", response_model=GeoReverseResponse)
def reverse_geocode(
    _user: CurrentUser,
    geocoder: Geocoder,
    lat: Annotated[float, Query(ge=-90.0, le=90.0)],
    lon: Annotated[float, Query(ge=-180.0, le=180.0)],
) -> GeoReverseResponse:
    """Look up the nearest address for WGS 84 coordinates. Requires a signed-in user."""
    try:
        validate_lat_lon(lat, lon)
    except InvalidCoordinateError as exc:
        raise ValidationFailedError(
            fields={"coordinates": "Coordinates are out of range."}
        ) from exc

    try:
        match = geocoder.reverse(lat, lon)
    except GeocoderError as exc:
        _raise_for_geocoder_error(exc)

    if match is None:
        return GeoReverseResponse(result=None, attribution=NOMINATIM_ATTRIBUTION)

    return GeoReverseResponse(
        result=GeoLocationOut(
            display_name=match.display_name,
            latitude=match.latitude,
            longitude=match.longitude,
        ),
        attribution=match.attribution,
    )


@router.get("/jurisdiction", response_model=GeoJurisdictionResponse)
def check_jurisdiction(
    _user: CurrentUser,
    db: DbSession,
    lat: Annotated[float, Query(ge=-90.0, le=90.0)],
    lon: Annotated[float, Query(ge=-180.0, le=180.0)],
    accuracy_m: Annotated[float | None, Query(ge=0.0, le=1_000_000.0)] = None,
) -> GeoJurisdictionResponse:
    """Check whether coordinates fall inside an active municipal boundary."""
    try:
        point = GeoPoint(latitude=lat, longitude=lon)
    except InvalidCoordinateError as exc:
        raise ValidationFailedError(
            fields={"coordinates": "Coordinates are out of range."}
        ) from exc

    result = lookup_jurisdiction(db, point, accuracy_m=accuracy_m)
    return GeoJurisdictionResponse(
        status=result.status,
        area_id=result.area_id,
        area_name=result.area_name,
        area_type=result.area_type,
        message=result.message,
    )
