"""Pydantic response schemas for GIS and geocoding endpoints."""

from pydantic import BaseModel


class GeoLocationOut(BaseModel):
    """A single geocoded address candidate."""

    display_name: str
    latitude: float
    longitude: float


class GeoSearchResponse(BaseModel):
    """Response for ``GET /geo/search``."""

    results: list[GeoLocationOut]
    attribution: str


class GeoReverseResponse(BaseModel):
    """Response for ``GET /geo/reverse``."""

    result: GeoLocationOut | None
    attribution: str


class GeoJurisdictionResponse(BaseModel):
    """Response for ``GET /geo/jurisdiction``."""

    status: str
    area_id: int | None = None
    area_name: str | None = None
    area_type: str | None = None
    message: str | None = None
