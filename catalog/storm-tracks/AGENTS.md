# storm-tracks: agent guide

Each row summarises one `SID` of [track-points](../track-points/AGENTS.md); read that guide for the meaning of the underlying columns and NCEI's caveats. Every query below was run against the published files.

## Layout

- Files: `storm-tracks/<decade>s/<season>/storm-tracks-<season>.parquet`; glob `s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/storm-tracks/*/*/storm-tracks-*.parquet` (set `s3_region = 'us-west-2'`, `s3_url_style = 'path'`).
- One row per `SID`; `SID` is unique across all seasons.
- `START_TIME` and `END_TIME` are UTC timestamps without time zone.

<!-- claim: SELECT SID FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/storm-tracks/2020s/2024/storm-tracks-2024.parquet') GROUP BY SID HAVING count(*) > 1 -->

## Join keys

- `SID` to track-points `SID` (one line to many points). Filter both on `SEASON` first, which selects one file per side.
- `USA_ATCF_ID` here is the first non-null ATCF ID of the storm's points; a storm made of several ATCF tracks lists only the first. Use track-points for the full list.

## CRS

`geometry` is a LineString, or a MultiLineString when the track crosses the antimeridian, in OGC:CRS84. The line is cut at ±180 with the crossing latitude interpolated linearly. `ST_Length` gives degrees, which mean nothing; use `ST_Length_Spheroid` after `SET geometry_always_xy = true;` (DuckDB spatial otherwise assumes latitude, longitude order), or project.

## How each summary is computed

From the storm's rows in track-points:

| Column | Computation |
|---|---|
| `NAME`, `BASIN`, `SUBBASIN` | Values at the earliest `ISO_TIME` |
| `BASINS` | Distinct `BASIN` values in order of first appearance, comma-separated |
| `TRACK_TYPE` | The storm's `TRACK_TYPE`; the build fails if one SID mixes types |
| `PROVISIONAL` | `TRACK_TYPE` is `PROVISIONAL`, `PROVISIONAL_spur`, `US-PROVISIONAL` or `US-PROVISIONAL_spur` |
| `WMO_WIND_MAX`, `USA_WIND_MAX`, `USA_SSHS_MAX` | `max()` over points |
| `WMO_PRES_MIN`, `USA_PRES_MIN`, `DIST2LAND_MIN` | `min()` over points |
| `LANDFALL` | Any point with `LANDFALL = 0` |
| `POINT_COUNT` | Number of points |

<!-- claim: SELECT t.SID FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/storm-tracks/2010s/2017/storm-tracks-2017.parquet') t JOIN (SELECT SID, count(*) AS n, max(USA_WIND) AS w FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/track-points/2010s/2017/track-points-2017.parquet') GROUP BY SID) p USING (SID) WHERE t.POINT_COUNT <> p.n OR t.USA_WIND_MAX IS DISTINCT FROM p.w -->

## Quirks

1. **Counting storms.** Leave out spurs: `TRACK_TYPE IN ('main', 'PROVISIONAL', 'US-PROVISIONAL')`. NCEI: "When counting TCs, spurs should be ignored in most cases" (technical details 5.3).
2. **Provisional storms** (`PROVISIONAL = true`) are real-time tracks. Their peak wind, category and even existence can change after reanalysis.
3. **`USA_SSHS_MAX` codes below 1 are not hurricane categories:** -1 tropical depression, 0 tropical storm, -2 subtropical, -3 disturbance, -4 post-tropical, -5 unknown. A storm the US agencies never reported has -5.
4. **`LANDFALL = true` is a 3-hour look-ahead from any point**, based on the storm centre and a land mask that leaves out islands under 1400 km² (column documentation). It is not an official landfall record; for the US, HURDAT2's `L` records (`USA_RECORD` in track-points) are.
5. **`BASIN` is the genesis basin.** A storm that formed in the eastern Pacific and crossed into the western Pacific has `BASIN = 'EP'` and `BASINS = 'EP,WP'`; filter on `BASINS LIKE '%WP%'` for "entered the western Pacific". The central Pacific is not a basin but the `CP` sub-basin of `EP`, so `BASINS` does not show a passage through it. Storms with any position there (formed there, or crossed into it, and possibly on into the western Pacific) are the distinct `SID`s of track-points with `SUBBASIN = 'CP'`; take the distinct set before joining, or each storm repeats once per position:

   ```sql
   INSTALL httpfs; LOAD httpfs;
   SELECT t.SID, t.NAME, t.BASIN, t.BASINS, t.USA_SSHS_MAX
   FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/storm-tracks/2010s/2015/storm-tracks-2015.parquet') t
   SEMI JOIN (SELECT SID FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/track-points/2010s/2015/track-points-2015.parquet') WHERE SUBBASIN = 'CP') USING (SID)
   ORDER BY t.START_TIME;
   ```

## Recipes

Every storm that entered more than one basin in one season:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT NAME, BASINS, USA_SSHS_MAX
FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/storm-tracks/2010s/2015/storm-tracks-2015.parquet')
WHERE BASINS LIKE '%,%' ORDER BY USA_SSHS_MAX DESC;
```

Tracks that passed within 100 km of a point (Manila), with their peak category, 2010 to 2019:

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SET s3_region = 'us-west-2'; SET s3_url_style = 'path';
SELECT SEASON, NAME, USA_SSHS_MAX
FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/storm-tracks/2010s/*/storm-tracks-*.parquet')
WHERE ST_DWithin(geometry, ST_Point(120.98, 14.60), 0.9)
  AND TRACK_TYPE = 'main'
ORDER BY SEASON, NAME;
```

`ST_DWithin` in degrees is a rough screen (0.9° is about 100 km at that latitude); refine with `ST_Distance_Sphere` on the points.

## Related collections

- [track-points](../track-points/AGENTS.md): the positions behind every line, with every agency's report.

## Provenance

Derived by `build_lines` in `tools/ibtracs.py` from the track-points table of the same build, so both collections always describe the same NCEI file.
