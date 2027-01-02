# Sentinel-2 Catalogue PoC --- Usage Guide

## 1. Overview

This guide describes how to run the GEE-free Sentinel-2 catalogue search
implemented for IDSS v2.0.

The script queries the Copernicus Data Space Ecosystem (CDSE) STAC API
for Sentinel-2 Level-2A products intersecting an AOI and acquired within
a requested date interval. Results are saved as JSON.

**This command searches the catalogue; it does not download the raster
products.**

## 2. Prerequisites

-   Project environment installed with `uv`.
-   Python environment used by the project.
-   A supported AOI file accepted by
    `app.services.aoi_parser.parse_aoi`.
-   Network access to `https://stac.dataspace.copernicus.eu/v1`.

The implementation dependency is `pystac-client`, added through the
project dependency manager.

## 3. Run the search

From the project root:

``` bash
uv run python scripts/search_sentinel2.py \
  --aoi data/canal_boundary_manually_drawn.kml \
  --start 2025-07-01 \
  --end 2025-09-30
```

Expected console output for the recorded test:

``` text
Products found: 46
Results saved to: data/catalogue_results/sentinel2_2025-07-01_2025-09-30.json
```

The number of products returned can change as the catalogue is updated
and depending on the AOI, dates and result limit.

## 4. Command-line arguments

  -----------------------------------------------------------------------
  Argument                Required                Description
  ----------------------- ----------------------- -----------------------
  `--aoi`                 Yes                     Path to the AOI input
                                                  file

  `--start`               Yes                     Start date,
                                                  `YYYY-MM-DD`

  `--end`                 Yes                     End date, `YYYY-MM-DD`

  `--output`              No                      JSON output path

  `--max-items`           No                      Maximum number of
                                                  catalogue items to
                                                  return; default is 100
  -----------------------------------------------------------------------

The search interval includes the full requested dates: start date at
00:00:00 UTC through end date at 23:59:59 UTC.

The script rejects a start date later than the end date.

## 5. Output location

If `--output` is omitted, the script writes to:

``` text
data/catalogue_results/sentinel2_<start>_<end>.json
```

For the example above:

``` text
data/catalogue_results/sentinel2_2025-07-01_2025-09-30.json
```

The output directory is created automatically if it does not exist.

## 6. JSON structure

The output contains:

-   `provider`: provider name;
-   `catalogue_api`: STAC API endpoint;
-   `collection`: queried collection;
-   `search_parameters`:
    -   `start_date`;
    -   `end_date`;
    -   `intersects` AOI geometry;
    -   `max_items`;
-   `result_count`: number of returned products;
-   `products`: list of STAC items.

Each product includes:

  -----------------------------------------------------------------------
  Field                               Description
  ----------------------------------- -----------------------------------
  `product_id`                        STAC item/product identifier

  `collection`                        Collection identifier

  `acquisition_date`                  Acquisition datetime

  `cloud_cover_percent`               `eo:cloud_cover`, when supplied

  `geometry`                          Product footprint geometry

  `bbox`                              Product bounding box

  `assets`                            Asset dictionary containing href,
                                      media type, title and roles

  `item_url`                          STAC item URL
  -----------------------------------------------------------------------

Asset hrefs are catalogue references. Some may use `s3://` URLs and may
require a supported S3 access configuration. HTTPS product-download
links may require CDSE authentication.

## 7. Cloud-cover behaviour

The current script records cloud-cover metadata but does not filter by
it. A returned product may have high cloud cover. For example, the
recorded live sample contained an item with `99.94%` cloud cover.

Do not assume that the first returned product is the clearest or most
suitable product. Apply a cloud-cover selection rule in a later
processing stage or extend the catalogue search implementation.

## 8. Authentication and downloads

The catalogue search was tested without supplying credentials and
returned 46 products.

A direct unauthenticated request to an OData product `$value` endpoint
returned HTTP 401. Therefore:

-   catalogue discovery worked anonymously in the tested run;
-   anonymous product download did not work;
-   authenticated product download has not yet been tested.

Do not treat this catalogue-search script as a downloader. An
authenticated download implementation is a separate follow-up task.

## 9. Troubleshooting

### Invalid date

Use ISO date format:

``` text
YYYY-MM-DD
```

Ensure the start date is not after the end date.

### No products returned

Check: - AOI file is valid and has a known CRS; - AOI is in the
geographic area and date range expected; - date interval is correct; -
network connectivity to the CDSE STAC endpoint.

A zero-result search is not necessarily an API failure.

### HTTP 401 from product download

A 401 response indicates that the unauthenticated download request was
not authorized. The current PoC does not implement token acquisition or
authenticated downloads.

### HTTP 404 from product download

Check that the URL is copied exactly. In shell commands, enclose URLs
containing `$value` in single quotes so Bash does not expand `$value` as
a shell variable.

## 10. Implementation references

-   `app/services/sentinel_catalogue.py`
-   `scripts/search_sentinel2.py`
-   `tests/test_sentinel_catalogue.py`

## 11. Official documentation

-   [CDSE STAC product
    catalogue](https://documentation.dataspace.copernicus.eu/APIs/STAC.html)
-   [CDSE Quotas and
    Limitations](https://documentation.dataspace.copernicus.eu/Quotas.html)
-   [Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/)
