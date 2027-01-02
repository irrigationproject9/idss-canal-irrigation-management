
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class AOIResponse(BaseModel):
    id: UUID
    name: str
    validation_status: str
    area_ha: float
    geometry_type: str
    source_crs: str


class AOIDetailResponse(AOIResponse):
    source: str
    geometry: dict[str, Any]


class GeoJSONSubmission(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    geojson: dict[str, Any]
