
import logging
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
from pyproj import CRS, Geod
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union
from shapely.validation import explain_validity, make_valid


logger = logging.getLogger(__name__)

STORAGE_CRS = "EPSG:4326"

SUPPORTED_FORMATS = {
    ".kml",
    ".geojson",
    ".json",
    ".gpkg",
    ".shp",
    ".fgb",
}


@dataclass
class ParsedAOI:
    geometry: MultiPolygon
    source_crs: str
    storage_crs: str
    area_ha: float
    bounding_box: tuple
    geometry_type: str
    is_valid: bool
    repair_applied: bool
    warnings: list[str]


def parse_aoi(
    file_path: str | Path,
    *,
    source_crs: str | None = None,
    repair_invalid: bool = False,
    expected_area_ha: float | None = None,
    area_tolerance_pct: float = 20.0,
) -> ParsedAOI:
    """
    Read, validate and normalize a polygonal AOI.

    Missing source CRS must be provided explicitly.
    Invalid geometries are rejected unless repair is requested.
    Output geometry is normalized to EPSG:4326.
    """

    path = Path(file_path)

    if not path.exists():
        raise FileNotFoundError(f"AOI file not found: {path}")

    if path.suffix.lower() not in SUPPORTED_FORMATS:
        raise ValueError(
            f"Unsupported vector format: {path.suffix}"
        )

    # Read vector data.
    try:
        gdf = gpd.read_file(path, engine="pyogrio")
    except Exception as exc:
        raise ValueError(
            f"Could not parse AOI file '{path}': {exc}"
        ) from exc

    if gdf.empty:
        raise ValueError("AOI file contains no features.")

    # Determine CRS explicitly.
    if gdf.crs is None:
        if source_crs is None:
            raise ValueError(
                "Source CRS is missing. Supply source_crs explicitly."
            )

        gdf = gdf.set_crs(source_crs)

    elif source_crs is not None:
        declared = CRS.from_user_input(gdf.crs)
        supplied = CRS.from_user_input(source_crs)

        if declared != supplied:
            raise ValueError(
                f"CRS conflict: file declares {declared.to_string()}, "
                f"but {supplied.to_string()} was supplied."
            )

    original_crs = CRS.from_user_input(gdf.crs)
    source_crs_name = original_crs.to_string()

    # Validate individual geometries.
    geometries = []
    repair_applied = False
    messages = []

    for index, geom in enumerate(gdf.geometry):

        if geom is None or geom.is_empty:
            raise ValueError(
                f"Feature {index} has empty or missing geometry."
            )

        if not isinstance(geom, (Polygon, MultiPolygon)):
            raise ValueError(
                f"Feature {index} has unsupported geometry type: "
                f"{geom.geom_type}. Only Polygon and MultiPolygon "
                "are supported."
            )

        if not geom.is_valid:
            reason = explain_validity(geom)

            if not repair_invalid:
                raise ValueError(
                    f"Feature {index} has invalid geometry: {reason}. "
                    "Use repair_invalid=True to request explicit repair."
                )

            logger.warning(
                "Repairing invalid AOI feature %s: %s",
                index,
                reason,
            )

            geom = make_valid(geom)
            repair_applied = True

            # Keep only polygonal components after repair.
            if geom.geom_type == "GeometryCollection":
                parts = [
                    part for part in geom.geoms
                    if isinstance(part, (Polygon, MultiPolygon))
                    and not part.is_empty
                ]

                if not parts:
                    raise ValueError(
                        f"Repair of feature {index} produced "
                        "no polygonal geometry."
                    )

                geom = unary_union(parts)

            if not isinstance(geom, (Polygon, MultiPolygon)):
                raise ValueError(
                    f"Repair of feature {index} produced unsupported "
                    f"geometry: {geom.geom_type}"
                )

            if not geom.is_valid:
                raise ValueError(
                    f"Feature {index} remains invalid after repair: "
                    f"{explain_validity(geom)}"
                )

            messages.append(
                f"Feature {index} was explicitly repaired."
            )

        geometries.append(geom)

    # Combine polygon features into one AOI.
    combined = unary_union(geometries)

    if combined.is_empty:
        raise ValueError("Combined AOI geometry is empty.")

    if not combined.is_valid:
        if not repair_invalid:
            raise ValueError(
                "Combined AOI geometry is invalid: "
                f"{explain_validity(combined)}"
            )

        logger.warning("Repairing invalid combined AOI geometry.")

        combined = make_valid(combined)
        repair_applied = True
        messages.append("Combined AOI geometry was repaired.")

    if isinstance(combined, Polygon):
        combined = MultiPolygon([combined])

    elif not isinstance(combined, MultiPolygon):
        raise ValueError(
            f"Unsupported combined geometry: {combined.geom_type}"
        )

    if not combined.is_valid or combined.is_empty:
        raise ValueError(
            "Final AOI geometry is empty or invalid: "
            f"{explain_validity(combined)}"
        )

    # Normalize to storage CRS.
    normalized = (
        gpd.GeoSeries([combined], crs=original_crs)
        .to_crs(STORAGE_CRS)
        .iloc[0]
    )

    # Remove Z coordinates because AOI storage uses 2D geometry.
    from shapely import force_2d

    normalized = force_2d(normalized)

    if not normalized.is_valid or normalized.is_empty:
        raise ValueError(
            "Normalized AOI geometry is empty or invalid."
        )

    # Coordinate plausibility checks.
    minx, miny, maxx, maxy = normalized.bounds

    if (
        minx < -180 or maxx > 180
        or miny < -90 or maxy > 90
    ):
        raise ValueError(
            "AOI coordinates fall outside valid WGS 84 "
            "longitude/latitude ranges."
        )

    # Geodesic area calculation using the WGS 84 ellipsoid.
    geod = Geod(ellps="WGS84")

    area_m2, _ = geod.geometry_area_perimeter(normalized)
    area_ha = abs(area_m2) / 10000

    if area_ha <= 0:
        raise ValueError("AOI area must be greater than zero.")

    # Optional expected-area plausibility check.
    if expected_area_ha is not None:
        if expected_area_ha <= 0 or area_tolerance_pct < 0:
            raise ValueError(
                "Expected area must be positive and tolerance "
                "must be non-negative."
            )

        deviation = (
            abs(area_ha - expected_area_ha)
            / expected_area_ha
        ) * 100

        if deviation > area_tolerance_pct:
            message = (
                f"AOI area {area_ha:.3f} ha differs from expected "
                f"area {expected_area_ha:.3f} ha by "
                f"{deviation:.2f}%."
            )

            messages.append(message)
            logger.warning(message)

    logger.info(
        "AOI parsed successfully: %s | %.3f hectares",
        path.name,
        area_ha,
    )

    return ParsedAOI(
        geometry=normalized,
        source_crs=source_crs_name,
        storage_crs=STORAGE_CRS,
        area_ha=area_ha,
        bounding_box=normalized.bounds,
        geometry_type=normalized.geom_type,
        is_valid=normalized.is_valid,
        repair_applied=repair_applied,
        warnings=messages,
    )
