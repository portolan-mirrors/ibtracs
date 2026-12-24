# IBTrACS storm tracks: one line per storm with lifetime summary

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/ibtracs/storm-tracks/collection.json) · [Source repository](https://github.com/portolan-mirrors/ibtracs) · [Report a problem](https://github.com/portolan-mirrors/ibtracs/issues) · [Hosting repository](https://source.coop/portolan-mirrors/ibtracs)

One row per storm in [IBTrACS v04r01](https://www.ncei.noaa.gov/products/international-best-track-archive), NOAA NCEI's global best track archive. Each row is the path a tropical cyclone took, drawn through its positions in [track-points](../track-points/README.md) in time order, with what a reader usually wants first about a storm: its name and season, the basin where it formed, when it started and ended, its peak wind and lowest pressure, the highest Saffir-Simpson category it reached, whether its centre came within 3 hours of landfall, and whether its track is still provisional.

This collection is derived by this mirror from the same CSV as track-points, not copied from NCEI's line shapefiles, so the two collections always agree: every summary column is a `max`, `min` or `bool_or` over the storm's points, defined in `table:columns`. `table:row_count` is the number of lines published, which includes spur tracks and leaves out storms with a single position, so it is not a storm count; see [AGENTS.md](./AGENTS.md) for counting storms. The collection `extent` gives the span; both change with every NCEI update.

Use it to map where storms went, pick out the storms that matter for a place or a season, or join back to the points for the detail. Read [AGENTS.md](./AGENTS.md) before you count storms.

## Files

One GeoParquet 2.0 file (zstd, with a `bbox` covering column) per season, grouped by decade:

`https://data.source.coop/portolan-mirrors/ibtracs/storm-tracks/<decade>s/<season>/storm-tracks-<season>.parquet`

A track that crosses the antimeridian is a MultiLineString cut at ±180. `storm-tracks.pmtiles` (layer `storm_tracks`) draws the tracks for the map styles: peak category (default), genesis basin, provisional status, and season. `items.parquet` lists the season items.

## Quick start

The strongest storms of one season by US 1-minute wind, any basin (DuckDB):

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SELECT NAME, BASIN, USA_WIND_MAX, WMO_PRES_MIN, START_TIME, END_TIME, LANDFALL
FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/storm-tracks/2010s/2019/storm-tracks-2019.parquet')
WHERE TRACK_TYPE = 'main'
ORDER BY USA_WIND_MAX DESC NULLS LAST LIMIT 5;
```

Category 4 and 5 storms per decade and basin, all seasons, through the bucket listing:

```sql
INSTALL httpfs; LOAD httpfs;
SET s3_region = 'us-west-2'; SET s3_url_style = 'path';
SELECT SEASON // 10 * 10 AS decade, BASIN, count(*) AS cat45_storms
FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/storm-tracks/*/*/storm-tracks-*.parquet')
WHERE USA_SSHS_MAX >= 4 AND TRACK_TYPE IN ('main', 'PROVISIONAL', 'US-PROVISIONAL')
GROUP BY ALL ORDER BY decade DESC, cat45_storms DESC LIMIT 10;
```

## Uses and limits

The lines inherit every limit of the points; read [Uses and limits](../track-points/README.md#uses-and-limits) there. In particular, `LANDFALL` comes from IBTrACS's land mask for every storm, whoever reported it, and lifetime peaks are not comparable across agencies or decades without the corrections NCEI describes. Use the lines to find and map storms; compute statistics from the points.

## Known limitations

- Storms with only one distinct position have no line; they are in track-points only. The collection field `ibtracs:skipped_single_position_storms` gives the current count.
- `PROVISIONAL` storms change when NCEI replaces real-time tracks with reanalysed ones; their summaries change with them.
- A storm no US agency reported (many early and non-US-monitored storms) has `USA_WIND_MAX` NULL and `USA_SSHS_MAX = -5` (unknown, not weak), so select reported categories with `USA_SSHS_MAX > -5`, not `IS NOT NULL`. `WMO_WIND_MAX` may still be present for it; use it with care, as it mixes 1-, 3- and 10-minute winds.

  <!-- claim: SELECT SID FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/storm-tracks/*/*/storm-tracks-*.parquet') WHERE USA_WIND_MAX IS NULL AND USA_SSHS_MAX IS DISTINCT FROM -5 -->
- A storm's category varies along its track; this line carries only its lifetime peak. For category by position, use track-points.
- Duplicated early storms and spurs carry over from the points; see [Uses and limits](../track-points/README.md#uses-and-limits) and the [track-points limitations](../track-points/README.md#known-limitations).

## Schema

Every column is derived from track-points by `tools/ibtracs.py`; the descriptions say how.

<!-- columns:begin -->
| Column | Type | Meaning |
|---|---|---|
| `SID` | string | Storm identifier, as in the track points. Join key to track-points. |
| `SEASON` | int32 | Season of the storm, as in the track points (Southern Hemisphere storms after 1 July count in the next year). |
| `NUMBER` | int32 | Cardinal number of the system for that season, as in the track points. |
| `NAME` | string | Storm name as in the track points; UNNAMED when no agency gave one. |
| `BASIN` | string | Basin of the first point of the track (genesis basin). Codes as in the track points. |
| `SUBBASIN` | string | Sub-basin of the first point of the track. Codes as in the track points. |
| `BASINS` | string | Every basin the track entered, comma-separated in order of first entry. |
| `TRACK_TYPE` | string | TRACK_TYPE of the storm's points (one value per storm in this release; the build fails if a storm mixes types). Spur tracks should usually be left out of storm counts. |
| `PROVISIONAL` | boolean | True when TRACK_TYPE is PROVISIONAL, PROVISIONAL_spur, US-PROVISIONAL or US-PROVISIONAL_spur: real-time data that NCEI replaces after reanalysis. |
| `USA_ATCF_ID` | string | First non-null USA_ATCF_ID of the storm's points. |
| `START_TIME` | timestamp | Earliest ISO_TIME of the storm's points, UTC. |
| `END_TIME` | timestamp | Latest ISO_TIME of the storm's points, UTC. |
| `POINT_COUNT` | int32 | Number of track points (rows in track-points) for the storm. |
| `WMO_WIND_MAX` | double | Maximum WMO_WIND over the storm's points, knots. Mixes averaging periods between agencies; see WMO_WIND. |
| `WMO_PRES_MIN` | double | Minimum WMO_PRES over the storm's points, mb. |
| `USA_WIND_MAX` | double | Maximum USA_WIND over the storm's points, knots (1-minute mean). The most consistent global wind column, but absent for many storms before the satellite era. |
| `USA_PRES_MIN` | double | Minimum USA_PRES over the storm's points, mb. |
| `USA_SSHS_MAX` | int32 | Maximum USA_SSHS over the storm's points (-5 to 5); 1 to 5 are Saffir-Simpson categories. Codes as in the track points. |
| `LANDFALL` | boolean | True when any point has LANDFALL = 0 (landfall within 3 hours of that point). |
| `DIST2LAND_MIN` | double | Minimum DIST2LAND over the storm's points, km. |
| `geometry` | geometry | LineString through the storm's positions in time order, or a MultiLineString when the track crosses the antimeridian, WKB, OGC:CRS84. Added by this mirror. |
| `bbox` | struct | Bounding box of the geometry (xmin, ymin, xmax, ymax), the GeoParquet 1.1 covering column; filter on it to skip row groups. Added by this mirror. |
<!-- columns:end -->

## License

License: US public domain. Works of the US Government are not subject to copyright ([17 U.S.C. 105](https://www.law.cornell.edu/uscode/text/17/105)); `license` is `other` in `collection.json` because SPDX has no identifier for it. NCEI asks users to cite [doi:10.25921/82ty-9e16](https://doi.org/10.25921/82ty-9e16) and Knapp et al. (2010), [doi:10.1175/2009BAMS2755.1](https://doi.org/10.1175/2009BAMS2755.1).

## Provenance

Producer of the underlying data: NOAA NCEI. Derived by `tools/build.py` in the [source repository](https://github.com/portolan-mirrors/ibtracs) from [ibtracs.ALL.list.v04r01.csv](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/), the same read as track-points.
