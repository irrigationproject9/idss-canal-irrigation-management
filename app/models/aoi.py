import uuid

from geoalchemy2 import Geometry
from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Numeric,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import UUID

from app.database import Base


class AOI(Base):
    __tablename__ = "aois"

    __table_args__ = (
        CheckConstraint(
            "validation_status IN ('pending', 'valid', 'invalid')",
            name="ck_aois_validation_status",
        ),
    )

    id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    name = Column(String(255), nullable=False, index=True)

    geom = Column(
        Geometry(
            geometry_type="MULTIPOLYGON",
            srid=4326,
            spatial_index=True,
        ),
        nullable=False,
    )

    area_ha = Column(Numeric(14, 3), nullable=False)

    source = Column(String(255), nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    validation_status = Column(
        String(20),
        nullable=False,
        default="pending",
    )

    source_crs = Column(
        String(32),
        nullable=False,
        default="EPSG:4326",
    )