
from datetime import date
from typing import Any

from pystac_client import Client
from shapely.geometry import mapping

STAC_URL = "https://stac.dataspace.copernicus.eu/v1"
COLLECTION = "sentinel-2-l2a"


def search_sentinel2(
    *,
    aoi_geometry,
    start_date: date,
    end_date: date,
    max_items: int = 100,
) -> dict[str, Any]:
    """Search CDSE for Sentinel-2 L2A products intersecting an AOI."""

    if start_date > end_date:
        raise ValueError("Start date must not be after end date.")

    catalog = Client.open(STAC_URL)

    geometry = mapping(aoi_geometry)

    datetime_range = (
        f"{start_date.isoformat()}T00:00:00Z/"
        f"{end_date.isoformat()}T23:59:59Z"
    )

    search = catalog.search(
        collections=[COLLECTION],
        intersects=geometry,
        datetime=datetime_range,
        max_items=max_items,
    )

    products = []

    for item in search.items():
        properties = item.properties

        assets = {
            key: {
                "href": asset.href,
                "type": asset.media_type,
                "title": asset.title,
                "roles": list(asset.roles or []),
            }
            for key, asset in item.assets.items()
        }

        acquisition_date = (
            item.datetime.isoformat()
            if item.datetime
            else properties.get("datetime")
        )

        products.append({
            "product_id": item.id,
            "collection": item.collection_id,
            "acquisition_date": acquisition_date,
            "cloud_cover_percent": properties.get("eo:cloud_cover"),
            "geometry": item.geometry,
            "bbox": item.bbox,
            "assets": assets,
            "item_url": item.get_self_href(),
        })

    return {
        "provider": "Copernicus Data Space Ecosystem",
        "catalogue_api": STAC_URL,
        "collection": COLLECTION,
        "search_parameters": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "intersects": geometry,
            "max_items": max_items,
        },
        "result_count": len(products),
        "products": products,
    }
