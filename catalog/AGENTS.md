# AGENTS.md: IBTrACS v04r01 mirror

Every claim here is quoted from NCEI's documentation or measured from the data with a query you can rerun.

## What this catalog holds

Root: `https://data.source.coop/portolan-mirrors/ibtracs/catalog.json`. Two collections built from one NCEI file, `ibtracs.ALL.list.v04r01.csv`:

- `track-points/`: one row per storm per time step, every CSV column under NCEI's name. Read [track-points/AGENTS.md](./track-points/AGENTS.md).
- `storm-tracks/`: one row per storm (`SID`) with at least two distinct positions, a line plus lifetime summaries derived from the points. Read [storm-tracks/AGENTS.md](./storm-tracks/AGENTS.md).

Both collections: one GeoParquet 2.0 file per `SEASON` at `<collection>/<decade>s/<season>/<collection>-<season>.parquet`, for example `track-points/1990s/1992/track-points-1992.parquet`. The decade directories are subcatalogs that only group items. `items.parquet` in each collection lists every season item (stac-geoparquet).

## How to read it

- One season: read its HTTPS URL directly.
- Several or all seasons: read the S3 glob in the collection's `partition:glob`. The bucket is public, in `us-west-2`, and its name has dots, so DuckDB needs `SET s3_url_style = 'path'`.
- Without S3 listing (browsers, plain HTTP clients): read the `assets.data.href` column of `items.parquet` to get every file URL.

```sql
INSTALL httpfs; LOAD httpfs;
SELECT id, "ibtracs:provisional_rows" AS provisional_rows, assets.data.href AS href
FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/track-points/items.parquet')
ORDER BY id DESC LIMIT 5;
```

## Join keys

`SID` (string) joins `storm-tracks` (unique per row) to `track-points` (many rows per SID). `SEASON` is the partition key in both, so filter on it first. `USA_ATCF_ID` joins to other US cyclone datasets; one storm can list several IDs separated by a colon.

## Quirks that produce silently wrong answers

- Provisional data: `TRACK_TYPE` `PROVISIONAL` and `US-PROVISIONAL` rows are real-time and will change. See the collection guides.
- Spurs: NCEI says "When counting storms, users should ignore spurs in the TRACK_TYPE variable". Count `TRACK_TYPE IN ('main', 'PROVISIONAL', 'US-PROVISIONAL')`.
- Seasons: "storms after July 1 are classified with the following year" in the Southern Hemisphere, so `SEASON` is not the calendar year of every point.
- Winds are not comparable across agencies: averaging periods differ (1, 2, 3 or 10 minutes) and NCEI states there is "no simple way to convert values of wind speeds between various agencies".
- `BASIN = 'NA'` is the North Atlantic, not a missing value. A CSV or pandas reader that maps `NA` to null drops it; the GeoParquet keeps it as a string.
- `LON` runs past 180 on tracks that cross the antimeridian; `geometry` is wrapped to -180..180.

## Structure

Structural links are relative. The root has an absolute `self` link. Item ids are the season year, unique within each collection.
