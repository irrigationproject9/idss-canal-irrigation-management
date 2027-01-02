from fastapi import FastAPI
import geopandas as gpd
from shapely.geometry import Point
import sqlalchemy
from sqlalchemy import text

from app.database import engine
from app.api.aoi import router as aoi_router

app = FastAPI(
    title="IDSS Canal Irrigation Backend",
    version="1.0.0",
    description="Intelligent Decision Support System for Canal Irrigation Management"
)

app.include_router(aoi_router)

@app.get("/health", tags=["Health Check"])
def health_check():
    """
    Health check endpoint verifying FastAPI and core geospatial/database modules.
    """
    # Quick test to ensure spatial packages are fully functional in memory
    p = Point(1.0, 1.0)
    
    return {
        "status": "healthy",
        "system": "IDSS Backend (Ubuntu)",
        "spatial_stack": "Operational",
        "test_point_wkt": p.wkt
    }

@app.get("/health/database", tags=["Health Check"])
def database_health_check():
    """Verify PostgreSQL and PostGIS connectivity."""

    with engine.connect() as connection:
        result = connection.execute(
            text("""
                SELECT
                    version() AS postgres_version,
                    PostGIS_Full_Version() AS postgis_version,
                    ST_Area(
                        ST_GeomFromText(
                            'POLYGON((
                                73.850 18.520,
                                73.851 18.520,
                                73.851 18.521,
                                73.850 18.521,
                                73.850 18.520
                            ))',
                            4326
                        )::geography
                    ) AS test_area_m2
            """)
        )

        row = result.fetchone()

    return {
        "status": "connected",
        "database": "PostgreSQL",
        "postgres_version": row.postgres_version,
        "postgis_version": row.postgis_version,
        "spatial_test": {
            "operation": "ST_Area",
            "result_m2": float(row.test_area_m2),
        },
    }
