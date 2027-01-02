# Sentinel-2 Catalogue PoC --- Test Report

**Project:** IDSS v2.0\
**Feature:** GEE-free Sentinel-2 catalogue discovery\
**Provider:** Copernicus Data Space Ecosystem (CDSE)\
**Test status:** Catalogue search and automated tests passed; product
download not yet verified\
**Report date:** 2 January 2027

## 1. Scope

This report records automated and live checks for the CDSE STAC
catalogue proof of concept.

The tested workflow searches Sentinel-2 Level-2A products using an AOI
and date interval, extracts product metadata and asset references, and
writes the results to JSON.

## 2. Automated tests

Test file:

``` text
tests/test_sentinel_catalogue.py
```

Command:

``` bash
uv run pytest tests/test_sentinel_catalogue.py -v
```

Observed result:

``` text
2 passed in 0.21s
```

Test coverage:

1.  `test_search_returns_product_metadata` --- verifies that the search
    result includes product metadata such as product ID, cloud cover,
    acquisition date and item URL.
2.  `test_search_rejects_reversed_dates` --- verifies that a start date
    later than the end date raises `ValueError`.

## 3. Live catalogue test

Command:

``` bash
uv run python scripts/search_sentinel2.py \
  --aoi data/canal_boundary_manually_drawn.kml \
  --start 2025-07-01 \
  --end 2025-09-30
```

Observed output:

``` text
Products found: 46
Results saved to: data/catalogue_results/sentinel2_2025-07-01_2025-09-30.json
```

Observed result details:

-   Provider: Copernicus Data Space Ecosystem.
-   Endpoint: `https://stac.dataspace.copernicus.eu/v1`.
-   Collection: `sentinel-2-l2a`.
-   Search dates: 2025-07-01 through 2025-09-30.
-   Result count: 46.
-   Output JSON:
    `data/catalogue_results/sentinel2_2025-07-01_2025-09-30.json`.

A sample item contained: - Product ID:
`S2B_MSIL2A_20250927T051649_N0511_R062_T43QHC_20250927T085933` -
Acquisition datetime: `2025-09-27T05:16:49.024000+00:00` - Cloud cover:
`99.94%` - STAC item URL and asset hrefs.

The sample's high cloud-cover value confirms that the current
implementation reports cloud cover but does not filter by it.

## 4. Spatial and temporal filtering

The live search completed using the AOI geometry and requested date
interval.

-   Spatial criterion: STAC `intersects` with the AOI geometry.
-   Temporal criterion: STAC `datetime` interval from the start date at
    00:00:00 UTC through the end date at 23:59:59 UTC.

The returned product footprints represent catalogue item/tile
geometries. An intersecting tile footprint does not mean every pixel in
the tile is inside the AOI.

## 5. Authentication and asset-download test

### Catalogue query

The live catalogue query succeeded without the user supplying CDSE
credentials. This is recorded as an anonymous catalogue-search success
for the tested endpoint and run.

### OData product download

An unauthenticated `curl` request was made to a product's OData `$value`
URL.

First attempt: - HTTP 404. - The URL was placed in double quotes; Bash
expanded `$value` as a shell variable, so the literal path segment was
not preserved.

Corrected attempt: - URL placed in single quotes. - HTTP 401
Unauthorized. - 96 bytes downloaded, representing a small error response
rather than a Sentinel-2 archive.

**Result:** anonymous product download failed with HTTP 401. No
successful product archive download has been demonstrated. Authenticated
download remains untested.

## 6. Quota and service constraints

The project records CDSE's published general-user quotas as operational
constraints. Quotas are service-specific and can change; consult the
official documentation before production use.

Reported limits relevant to general-user data access include: - IAD
transfers: up to 12 TB per rolling 30-day period; - 4 concurrent
connections; - 20 MB/s bandwidth per connection; - 2,000 requests per
minute; - 100 active sessions; - DAD transfers: 0.1 TB per month and one
concurrent order.

The PoC does not perform bulk downloads and does not currently implement
quota-aware concurrency, throttling, retry/backoff or transfer
monitoring.

Official source: [CDSE Quotas and
Limitations](https://documentation.dataspace.copernicus.eu/Quotas.html).

## 7. Acceptance criteria

  -----------------------------------------------------------------------
  Criterion               Result                  Evidence
  ----------------------- ----------------------- -----------------------
  Provider and access     Pass                    CDSE STAC documented
  method documented                               

  Script accepts AOI and  Pass                    CLI tested
  dates                                           

  Spatial filtering       Pass                    AOI `intersects` search

  Temporal filtering      Pass                    Date interval search

  Product ID and          Pass                    Present in JSON
  acquisition date                                

  Cloud cover when        Pass                    `eo:cloud_cover`
  available                                       captured

  Cloud-cover filtering   Not implemented         Metadata only

  Asset/download          Pass for metadata       Asset hrefs and media
  information                                     types saved

  Actual product download Not verified            Unauthenticated OData
                                                  request returned 401

  Search                  Pass                    Live JSON output
  parameters/results                              generated
  saved to JSON                                   

  Authentication findings Pass                    Anonymous search;
  documented                                      download requires
                                                  authorization

  Quotas and blockers     Pass                    CDSE quota page
  documented                                      referenced
  -----------------------------------------------------------------------

## 8. Known issues and follow-up work

1.  Implement CDSE authentication/token handling for product downloads.
2.  Test an authenticated download and validate the resulting archive.
3.  Add configurable cloud-cover filtering.
4.  Add quota-aware download scheduling and concurrency limits.
5.  Add handling for throttling and transient service errors.
6.  Consider persistence of selected products and download state in the
    IDSS database.

## 9. Overall result

The catalogue proof of concept meets the core discovery acceptance
criteria: it accepts an AOI and date range, performs spatial and
temporal filtering through CDSE STAC, extracts metadata and asset
references, and saves the search results to JSON. The automated tests
passed.

The PoC is not yet an end-to-end imagery acquisition pipeline. Catalogue
search succeeded anonymously, but the unauthenticated OData download
returned HTTP 401. Authenticated download and cloud-cover filtering are
explicit follow-up items.
