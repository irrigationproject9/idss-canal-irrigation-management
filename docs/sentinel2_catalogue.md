# Sentinel-2 Catalogue Provider Evaluation and Design

**Project:** IDSS v2.0\
**Status:** Proof of concept implemented; catalogue search verified\
**Provider:** Copernicus Data Space Ecosystem (CDSE)\
**Access method:** CDSE STAC API\
**Last reviewed:** 2 January 2027

## 1. Purpose

This document records the provider and access-route evaluation for a
GEE-free Sentinel-2 catalogue proof of concept. The PoC discovers
Sentinel-2 Level-2A products intersecting a supplied Area of Interest
(AOI) and falling within a requested acquisition-date range. It saves
catalogue metadata and asset references as JSON.

The PoC is a catalogue-discovery implementation. It does not yet
download or process Sentinel-2 raster data.

## 2. Selected provider and access route

The selected provider is the **Copernicus Data Space Ecosystem (CDSE)**,
using its STAC-compatible catalogue.

  Setting               Value
  --------------------- -------------------------------------------
  Provider              Copernicus Data Space Ecosystem
  API                   STAC
  Catalogue endpoint    `https://stac.dataspace.copernicus.eu/v1`
  Collection            `sentinel-2-l2a`
  Client library        `pystac-client`
  Google Earth Engine   Not used
  EODAG                 Not used in this PoC

A direct STAC client was selected because the task is limited to
catalogue search and metadata retrieval. EODAG would introduce an
additional abstraction that is not needed for this initial workflow.

Official references: - [CDSE STAC product catalogue
documentation](https://documentation.dataspace.copernicus.eu/APIs/STAC.html) -
[CDSE Quotas and
Limitations](https://documentation.dataspace.copernicus.eu/Quotas.html) -
[Copernicus Data Space Ecosystem](https://dataspace.copernicus.eu/)

## 3. Implemented workflow

The current workflow is:

1.  Accept an AOI file path and start/end dates through a command-line
    script.
2.  Parse and normalize the AOI using the existing AOI parser.
3.  Convert the AOI geometry to GeoJSON-compatible geometry for the STAC
    `intersects` search.
4.  Query the `sentinel-2-l2a` collection using:
    -   spatial intersection with the AOI;
    -   a UTC datetime interval covering the requested start and end
        dates;
    -   a configurable maximum number of returned items.
5.  Extract product metadata and asset references from each STAC item.
6.  Save the search parameters and returned products to a JSON file.

### Relevant implementation files

-   `app/services/sentinel_catalogue.py` --- CDSE STAC client and
    product metadata extraction.
-   `scripts/search_sentinel2.py` --- command-line entry point and JSON
    output.
-   `tests/test_sentinel_catalogue.py` --- automated tests for metadata
    extraction and reversed date ranges.

### Search parameters

The service uses the CDSE STAC endpoint and the `sentinel-2-l2a`
collection. The search applies the AOI geometry using STAC `intersects`
and the temporal interval using the STAC `datetime` parameter.

The CLI accepts: - `--aoi`: AOI file path; - `--start`: start date in
`YYYY-MM-DD` format; - `--end`: end date in `YYYY-MM-DD` format; -
`--output`: optional JSON output path; - `--max-items`: optional result
limit (default 100).

## 4. Metadata captured

For each returned STAC item, the PoC records:

-   product/item ID;
-   collection ID;
-   acquisition datetime;
-   cloud-cover percentage when the `eo:cloud_cover` property is
    present;
-   product geometry and bounding box;
-   asset keys and each asset's:
    -   href;
    -   media type;
    -   title;
    -   roles;
-   STAC item self URL.

The returned asset references may include `s3://` paths as well as HTTPS
URLs. An asset reference in catalogue metadata should not be interpreted
as proof that the asset can be downloaded anonymously or directly from
an ordinary HTTP client.

## 5. Authentication findings

### Catalogue search

The catalogue search returned 46 products in the recorded test without
the user supplying CDSE credentials. This supports the conclusion that
the tested STAC catalogue search was accessible anonymously in that run.

This finding applies to catalogue discovery only. It does not imply that
product data downloads are anonymous.

### Product download

A direct unauthenticated request was made to a product's OData `$value`
download endpoint using `curl`.

-   First attempt: HTTP 404. The URL was enclosed in double quotes,
    causing the shell to expand `$value` as an environment variable.
-   Corrected attempt: URL enclosed in single quotes, preserving the
    literal `$value` path segment.
-   Corrected response: HTTP 401 Unauthorized.
-   Downloaded response body: 96 bytes; this was an error response, not
    a Sentinel-2 product.

**Conclusion:** anonymous catalogue search was successful; anonymous
product download was not. The product download route requires
authentication or an authorized access context. Authenticated product
download has not yet been tested.

## 6. Cloud-cover handling

The PoC extracts `eo:cloud_cover` from STAC item properties when
available and writes it to JSON.

**Cloud cover is metadata only in the current implementation.** It is
not used as a server-side search filter, nor is a post-search
cloud-cover filter applied by the PoC.

The live result sample included a product with cloud cover of 99.94%.
This demonstrates why downstream selection should apply a cloud-cover
policy before choosing imagery for analysis.

## 7. Quotas and operational constraints

CDSE publishes service quotas and limitations. The applicable quota
depends on the access interface and data availability category. The
limits below are the general-user figures supplied for this project and
should be rechecked against the official quota page before production
deployment because CDSE may revise them.

### Immediately available data (IAD) transfer/access limits

  Limit                          Reported general-user allocation
  ---------------------------- ----------------------------------
  Rolling transfer allowance      Up to 12 TB per rolling 30 days
  Concurrent connections                                        4
  Bandwidth per connection                                20 MB/s
  Requests                                       2,000 per minute
  Active sessions                                             100

### Deferred/on-demand data (DAD)

  Limit                  Reported general-user allocation
  -------------------- ----------------------------------
  Transfer allowance                     0.1 TB per month
  Concurrent orders                                     1

Other CDSE services, including Sentinel Hub, openEO, Data Workspace and
direct COG access, have separate quotas. Those quotas are not directly
interchangeable with the STAC catalogue search or OData product-download
limits.

The PoC does not currently implement quota monitoring, retry/backoff
handling, download concurrency management, or transfer accounting.

**Operational recommendation:** keep catalogue search and product
download as separate stages. Add authentication, bounded concurrency,
retry/backoff for transient failures, and quota-aware download
scheduling before implementing bulk downloads.

Official reference: [CDSE Quotas and
Limitations](https://documentation.dataspace.copernicus.eu/Quotas.html).

## 8. Proof-of-concept test evidence

### Live catalogue test

Command:

``` bash
uv run python scripts/search_sentinel2.py \
  --aoi data/canal_boundary_manually_drawn.kml \
  --start 2025-07-01 \
  --end 2025-09-30
```

Observed result:

-   Products found: **46**
-   JSON output:
    `data/catalogue_results/sentinel2_2025-07-01_2025-09-30.json`
-   Collection: `sentinel-2-l2a`
-   Spatial and temporal search completed successfully.

The sample result included product ID
`S2B_MSIL2A_20250927T051649_N0511_R062_T43QHC_20250927T085933`,
acquisition datetime `2025-09-27T05:16:49.024000+00:00`, and cloud cover
`99.94`.

### Automated tests

`tests/test_sentinel_catalogue.py` was run with:

``` bash
uv run pytest tests/test_sentinel_catalogue.py -v
```

Observed result: **2 passed**.

The tests cover product metadata extraction and rejection of a reversed
date range.

### Download access test

An unauthenticated OData product download attempt returned HTTP 401
after correcting shell quoting. No product archive was downloaded.
Authenticated download remains unverified.

## 9. Acceptance-criteria status

  -----------------------------------------------------------------------
  Acceptance criterion    Status                  Evidence / note
  ----------------------- ----------------------- -----------------------
  Provider and access     Complete                CDSE STAC selected
  method documented                               

  Script accepts AOI and  Complete                CLI arguments
  start/end dates                                 implemented

  Spatial filtering       Complete                STAC `intersects`

  Temporal filtering      Complete                STAC `datetime`
                                                  interval

  Product ID and          Complete                Included in JSON
  acquisition date                                

  Cloud cover when        Complete                Metadata captured; not
  available                                       filtered

  Asset/download          Complete for catalogue  Asset hrefs and media
  information             metadata                types captured; actual
                                                  download not completed

  Catalogue               Complete                Live JSON output
  parameters/results                              generated
  saved as JSON                                   

  Authentication          Partial / tested        Search anonymous;
  documented              boundary                unauthenticated
                                                  download returned 401;
                                                  authenticated download
                                                  not tested

  Quotas and blockers     Complete for PoC        Official quota page
  documented                                      referenced; limits
                                                  should be rechecked
                                                  before production
  -----------------------------------------------------------------------

## 10. Known limitations and next steps

1.  Add an authenticated CDSE download client and test a real product
    download.
2.  Add configurable cloud-cover filtering, either through STAC query
    support where available or post-filtering returned items.
3.  Validate `max_items` as a positive integer and consider
    pagination/large-result behaviour.
4.  Add structured handling for authentication errors, throttling,
    transient network failures and unavailable products.
5.  Add quota-aware concurrency and retry/backoff before bulk downloads.
6.  Consider persisting selected product metadata in the application
    database once the downstream imagery workflow is defined.

## 11. Conclusion

The GEE-free Sentinel-2 catalogue proof of concept successfully
demonstrates CDSE STAC discovery for an AOI and date interval, including
metadata and asset-reference extraction to JSON. The catalogue search
worked without credentials in the tested run. Actual product download is
not yet demonstrated: an unauthenticated OData download returned HTTP
401. This is the main outstanding integration step before the project
can claim end-to-end Sentinel-2 data acquisition.
