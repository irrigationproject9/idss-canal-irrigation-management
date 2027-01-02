
import json
import logging
import tempfile
import zipfile

from pathlib import Path, PurePosixPath
from typing import Any
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
)
from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.aoi import AOI
from app.repositories.aoi import create_aoi, get_aoi
from app.schemas.aoi import (
    AOIDetailResponse,
    AOIResponse,
    GeoJSONSubmission,
)
from app.services.aoi_parser import parse_aoi


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/aoi", tags=["AOI"])

MAX_UPLOAD_SIZE = 50 * 1024 * 1024

ALLOWED_UPLOADS = {".kml", ".geojson", ".json", ".zip"}


def _safe_extract_shapefile(
    archive_path: Path,
    destination: Path,
) -> Path:
    """Safely extract a ZIP containing one Shapefile."""

    
    destination.mkdir(parents=True, exist_ok=True)

    try:
        with zipfile.ZipFile(archive_path) as archive:
            members = archive.infolist()

            if not members:
                raise ValueError("The ZIP archive is empty.")

            total_size = sum(member.file_size for member in members)

            if total_size > 200 * 1024 * 1024:
                raise ValueError(
                    "Extracted Shapefile archive exceeds 200 MB."
                )

            for member in members:
                normalized_name = member.filename.replace("\\", "/")
                member_path = PurePosixPath(normalized_name)

                if (
                    member_path.is_absolute()
                    or ".." in member_path.parts
                    or not member_path.parts
                ):
                    raise ValueError("ZIP contains an unsafe file path.")

                if (member.external_attr >> 16) & 0o170000 == 0o120000:
                    raise ValueError("ZIP contains a symbolic link.")

            archive.extractall(destination)

    except zipfile.BadZipFile as exc:
        raise ValueError("Uploaded ZIP file is invalid.") from exc

    shapefiles = [
        path for path in destination.rglob("*")
        if path.is_file() and path.suffix.lower() == ".shp"
    ]

    if len(shapefiles) != 1:
        raise ValueError(
            "ZIP must contain exactly one Shapefile (.shp)."
        )

    shp_path = shapefiles[0]
    existing_extensions = {
        path.suffix.lower()
        for path in shp_path.parent.iterdir()
        if path.is_file() and path.stem.lower() == shp_path.stem.lower()
    }

    for extension in (".shx", ".dbf"):
        if extension not in existing_extensions:
            raise ValueError(
                f"Shapefile is missing required {extension} sidecar."
            )

    return shp_path


def _save_parsed_aoi(
    db: Session,
    *,
    parsed: Any,
    name: str,
    source: str,
) -> AOIResponse:
    """Persist a validated AOI and prepare its API response."""

    if not parsed.is_valid:
        raise ValueError("AOI geometry is invalid.")

    if parsed.geometry_type != "MultiPolygon":
        raise ValueError("AOI must be a MultiPolygon.")

    source_srid = 4326

    # The parser has already normalized geometry to EPSG:4326.
    aoi = create_aoi(
        db,
        name=name,
        geometry_wkt=parsed.geometry.wkt,
        source=source,
        source_crs=parsed.source_crs,
        source_srid=source_srid,
        validation_status="pending",
    )

    return AOIResponse(
        id=aoi.id,
        name=aoi.name,
        validation_status=aoi.validation_status,
        area_ha=float(aoi.area_ha),
        geometry_type="MultiPolygon",
        source_crs=aoi.source_crs,
    )


@router.post(
    "",
    response_model=AOIResponse,
    status_code=201,
)
async def upload_aoi(
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    source_crs: str | None = Form(default=None),
    db: Session = Depends(get_db),
):
    """
    Upload an AOI as KML, GeoJSON, or a ZIP containing a Shapefile.

    Duplicate policy: every successful submission creates a new AOI.
    """

    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower()

    if suffix not in ALLOWED_UPLOADS:
        raise HTTPException(
            status_code=415,
            detail=(
                "Unsupported file format. Upload KML, GeoJSON, "
                "or a ZIP containing a Shapefile."
            ),
        )

    try:
        content = await file.read(MAX_UPLOAD_SIZE + 1)

        if len(content) > MAX_UPLOAD_SIZE:
            raise HTTPException(
                status_code=413,
                detail="Upload exceeds the 50 MB size limit.",
            )

        with tempfile.TemporaryDirectory(prefix="idss_aoi_") as tmp:
            temp_dir = Path(tmp)
            upload_path = temp_dir / filename
            upload_path.write_bytes(content)

            if suffix == ".zip":
                parse_path = _safe_extract_shapefile(
                    upload_path,
                    temp_dir / "extracted",
                )
                temp_source = parse_path.parent
            else:
                parse_path = upload_path
                temp_source = temp_dir

            # Keep extracted files separate from the uploaded ZIP.
            if suffix == ".zip":
                parse_path.parent.mkdir(parents=True, exist_ok=True)

            parsed = parse_aoi(
                parse_path,
                source_crs=source_crs,
            )

            response = _save_parsed_aoi(
                db,
                parsed=parsed,
                name=(name or Path(filename).stem),
                source=filename,
            )

            return response

    except HTTPException:
        raise

    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except SQLAlchemyError as exc:
        logger.exception("Database error while saving AOI.")
        raise HTTPException(
            status_code=500,
            detail="AOI could not be saved to the database.",
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected error while processing AOI.")
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while processing AOI.",
        ) from exc

    finally:
        await file.close()


@router.post(
    "/geojson",
    response_model=AOIResponse,
    status_code=201,
)
def submit_geojson(
    submission: GeoJSONSubmission,
    db: Session = Depends(get_db),
):
    """
    Submit map-drawn GeoJSON.

    GeoJSON coordinates are interpreted as WGS84 longitude/latitude
    (EPSG:4326), following RFC 7946.
    """

    geojson = submission.geojson

    allowed_types = {
        "Polygon",
        "MultiPolygon",
        "Feature",
        "FeatureCollection",
    }

    if geojson.get("type") not in allowed_types:
        raise HTTPException(
            status_code=422,
            detail="Expected a Polygon, MultiPolygon, Feature, "
                   "or FeatureCollection GeoJSON object.",
        )

    try:
        with tempfile.TemporaryDirectory(prefix="idss_geojson_") as tmp:
            geojson_path = Path(tmp) / "submitted.geojson"

            geojson_path.write_text(
                json.dumps(geojson),
                encoding="utf-8",
            )

            parsed = parse_aoi(
                geojson_path,
                source_crs="EPSG:4326",
            )

            return _save_parsed_aoi(
                db,
                parsed=parsed,
                name=submission.name,
                source="map-drawn-geojson",
            )

    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except SQLAlchemyError as exc:
        logger.exception("Database error while saving GeoJSON AOI.")
        raise HTTPException(
            status_code=500,
            detail="AOI could not be saved to the database.",
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected GeoJSON processing error.")
        raise HTTPException(
            status_code=500,
            detail="An unexpected error occurred while processing AOI.",
        ) from exc


@router.get(
    "/{aoi_id}",
    response_model=AOIDetailResponse,
)
def retrieve_aoi(
    aoi_id: UUID,
    db: Session = Depends(get_db),
):
    """Retrieve AOI metadata and its stored GeoJSON geometry."""

    aoi = get_aoi(db, aoi_id)

    if aoi is None:
        raise HTTPException(
            status_code=404,
            detail=f"AOI with ID {aoi_id} was not found.",
        )

    try:
        geometry_json = db.scalar(
            select(func.ST_AsGeoJSON(AOI.geom)).where(
                AOI.id == aoi_id
            )
        )

        if geometry_json is None:
            raise HTTPException(
                status_code=500,
                detail="Could not retrieve AOI geometry.",
            )

        return AOIDetailResponse(
            id=aoi.id,
            name=aoi.name,
            validation_status=aoi.validation_status,
            area_ha=float(aoi.area_ha),
            geometry_type="MultiPolygon",
            source_crs=aoi.source_crs,
            source=aoi.source,
            geometry=json.loads(geometry_json),
        )

    except HTTPException:
        raise

    except SQLAlchemyError as exc:
        logger.exception("Database error while retrieving AOI.")
        raise HTTPException(
            status_code=500,
            detail="Could not retrieve AOI.",
        ) from exc
