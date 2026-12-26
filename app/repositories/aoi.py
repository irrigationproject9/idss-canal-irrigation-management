from uuid import UUID

from geoalchemy2 import Geography, WKTElement
from sqlalchemy import cast, func, select
from sqlalchemy.orm import Session

from app.models.aoi import AOI


STORAGE_SRID = 4326


def create_aoi(
    db: Session,
    *,
    name: str,
    geometry_wkt: str,
    source: str,
    source_crs: str = "EPSG:4326",
    source_srid: int = 4326,
    validation_status: str = "pending",
) -> AOI:
    """
    Insert an AOI, normalize its geometry to EPSG:4326,
    and calculate its geodesic area in hectares.

    geometry_wkt must contain Polygon or MultiPolygon WKT
    in the CRS identified by source_srid.
    """

    source_geometry = WKTElement(
        geometry_wkt,
        srid=source_srid,
    )

    normalized_geometry = func.ST_Multi(
        func.ST_Transform(source_geometry, STORAGE_SRID)
    )

    aoi = AOI(
        name=name,
        geom=normalized_geometry,
        area_ha=0,
        source=source,
        source_crs=source_crs,
        validation_status=validation_status,
    )

    try:
        db.add(aoi)
        db.flush()

        geography = cast(
            AOI.geom,
            Geography(srid=STORAGE_SRID),
        )

        area = db.scalar(
            select(func.ST_Area(geography) / 10000).where(
                AOI.id == aoi.id
            )
        )

        aoi.area_ha = area

        db.commit()
        db.refresh(aoi)

        return aoi

    except Exception:
        db.rollback()
        raise


def get_aoi(db: Session, aoi_id: UUID) -> AOI | None:
    """Retrieve an AOI by its UUID."""
    return db.get(AOI, aoi_id)


def list_aois(db: Session) -> list[AOI]:
    """Retrieve all AOIs."""
    return list(
        db.scalars(
            select(AOI).order_by(AOI.created_at.desc())
        ).all()
    )


def verify_aoi(db: Session, aoi_id: UUID) -> dict | None:
    """
    Verify geometry validity, geometry type, SRID,
    and calculated area.
    """

    geography = cast(
        AOI.geom,
        Geography(srid=STORAGE_SRID),
    )

    statement = (
        select(
            func.ST_IsValid(AOI.geom).label("is_valid"),
            func.ST_SRID(AOI.geom).label("srid"),
            func.GeometryType(AOI.geom).label("geometry_type"),
            (
                func.ST_Area(geography) / 10000
            ).label("area_ha"),
        )
        .where(AOI.id == aoi_id)
    )

    result = db.execute(statement).mappings().first()

    return dict(result) if result else None