# IBTrACS global tropical cyclone best tracks (v04r01)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/ibtracs/catalog.json) · [Source repository](https://github.com/portolan-mirrors/ibtracs) · [Report a problem](https://github.com/portolan-mirrors/ibtracs/issues) · [Hosting repository](https://source.coop/portolan-mirrors/ibtracs)

A cloud-native mirror of the [International Best Track Archive for Climate Stewardship (IBTrACS)](https://www.ncei.noaa.gov/products/international-best-track-archive), version 04r01, from NOAA's National Centers for Environmental Information (NCEI). NCEI describes IBTrACS as "the most complete global collection of tropical cyclones available". It merges the best track data of the WMO regional centres and other agencies (US NHC and JTWC, JMA Tokyo, CMA, Hong Kong, KMA, IMD New Delhi, Météo-France La Réunion, the Australian Bureau of Meteorology, Fiji, New Zealand, and several historical datasets) into one record. Each record is one storm at one time: its position, its wind and pressure as each agency reported them, its storm type, and its distance to land.

Hazard analysts, insurers and climate researchers use it to study how often storms reach a coast and how strong they are when they do. NCEI's own [technical details](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/doc/IBTrACS_version4r01_Technical_Details.pdf) are the place to start before any count or trend: they describe the wind-averaging differences, the provisional data, and the storm-count pitfalls this catalog's guides repeat.

NCEI publishes IBTrACS as CSV, netCDF and shapefiles. This mirror reads the CSV `ibtracs.ALL.list.v04r01.csv` and publishes:

| Collection | What a row is | Open |
|---|---|---|
| [track-points](./track-points/README.md) | One storm position at one time, with every column of NCEI's CSV | [data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/ibtracs/track-points/collection.json) · [agent guide](./track-points/AGENTS.md) |
| [storm-tracks](./storm-tracks/README.md) | One storm: a line through its positions, with lifetime peak wind, lowest pressure and category | [data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/ibtracs/storm-tracks/collection.json) · [agent guide](./storm-tracks/AGENTS.md) |

Both are GeoParquet, one file per season, grouped into one subcatalog per decade, each with PMTiles vector tiles and several map styles. Row counts and extents are in each collection's `table:row_count` and `extent`; they change with every NCEI update, so this page does not repeat them. Read [AGENTS.md](./AGENTS.md) before you query.

## Quick start

The North Atlantic storms of one season, peak wind first (DuckDB):

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SELECT NAME, USA_SSHS_MAX, USA_WIND_MAX, START_TIME
FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/storm-tracks/2020s/2024/storm-tracks-2024.parquet')
WHERE BASIN = 'NA'
ORDER BY USA_WIND_MAX DESC NULLS LAST;
```

Every season at once, through the bucket listing (`partition:glob` in each collection):

```sql
INSTALL httpfs; LOAD httpfs;
SET s3_region = 'us-west-2'; SET s3_url_style = 'path';
SELECT SEASON, count(*) AS storms
FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/storm-tracks/*/*/storm-tracks-*.parquet')
WHERE TRACK_TYPE = 'main' AND USA_SSHS_MAX >= 1 AND BASIN = 'NA'
GROUP BY SEASON ORDER BY SEASON DESC LIMIT 10;
```

## Provisional and final data

IBTrACS mixes two kinds of track. `main` tracks have had reanalysis by the agencies. `PROVISIONAL` and `US-PROVISIONAL` tracks are real-time data that NCEI replaces when the agencies reanalyse the storm, "usually within 2 years of the storm's occurrence" ([column documentation](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/doc/IBTrACS_v04r01_column_documentation.pdf)). Every point carries `TRACK_TYPE`, every storm line carries `PROVISIONAL`, every season item carries `ibtracs:provisional_rows`, and each collection lists `ibtracs:provisional_seasons`. Filter on them when consistency matters more than recency.

## How this mirror stays current

NCEI states that IBTrACS v04r01 "is updated three times a week (usually on Sunday, Tuesday, and Thursday)" ([product page](https://www.ncei.noaa.gov/products/international-best-track-archive)), and that an update rewrites existing records, not only appends. A scheduled GitHub Actions workflow ([sync.yml](https://github.com/portolan-mirrors/ibtracs/blob/main/.github/workflows/sync.yml)) runs every day with no person or agent involved:

1. It sends one HEAD request for the CSV and compares the `ETag`, `Last-Modified` and `Content-Length` with `state/partitions.json` in the repository. Most days nothing changed and the run stops there.
2. When the CSV changed, it downloads it, rebuilds every season, and hashes each season's rows. A season whose hash is unchanged is byte-identical and is not uploaded again.
3. A changed season replaces the published file. If the previous file held no provisional rows, it is first kept under the item's `versions/` directory as an `archive` asset, so a reanalysis of a final season never loses the earlier values. Provisional seasons are replaced in place.
4. It runs the catalog gates, publishes to Source Cooperative through the portolan-mirrors OIDC role, runs the documented queries against the bucket, and commits the new state to `main`.

Each collection's `updated` is the time of the last sync that changed data, and `ibtracs:source_updated` is NCEI's `Last-Modified` time for the CSV that sync read.

## License and citation

US public domain: works of the US Government are not subject to copyright ([17 U.S.C. 105](https://www.law.cornell.edu/uscode/text/17/105)). NCEI's [metadata record](https://www.ncei.noaa.gov/access/metadata/landing-page/bin/iso?id=gov.noaa.ncdc:C01552) adds that "NOAA and NCEI cannot provide any warranty as to the accuracy, reliability, or completeness of furnished data", and asks users to cite both:

- Gahtan, J., K. R. Knapp, C. J. Schreck, H. J. Diamond, J. P. Kossin, M. C. Kruk, 2024: International Best Track Archive for Climate Stewardship (IBTrACS) Project, Version 4r01. NOAA National Centers for Environmental Information. [doi:10.25921/82ty-9e16](https://doi.org/10.25921/82ty-9e16)
- Knapp, K. R., M. C. Kruk, D. H. Levinson, H. J. Diamond, and C. J. Neumann, 2010: The International Best Track Archive for Climate Stewardship (IBTrACS): Unifying tropical cyclone best track data. Bulletin of the American Meteorological Society, 91, 363-376. [doi:10.1175/2009BAMS2755.1](https://doi.org/10.1175/2009BAMS2755.1)

## Provenance

Producer: NOAA NCEI ([IBTrACS product page](https://www.ncei.noaa.gov/products/international-best-track-archive)). Source file: [ibtracs.ALL.list.v04r01.csv](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/). Host: Portolan Mirrors on [Source Cooperative](https://source.coop/portolan-mirrors/ibtracs); contact nissim@radiant.earth or [open an issue](https://github.com/portolan-mirrors/ibtracs/issues). The conversion is `tools/build.py` in the [source repository](https://github.com/portolan-mirrors/ibtracs). The catalog icon is a tropical cyclone symbol drawn for this mirror; it is not a NOAA mark.
