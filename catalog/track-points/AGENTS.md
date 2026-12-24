# track-points: agent guide

Quoted text comes from NCEI's [column documentation](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/doc/IBTrACS_v04r01_column_documentation.pdf) ("coldoc") or [technical details](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/doc/IBTrACS_version4r01_Technical_Details.pdf) ("tech"). Every query below was run against the published files.

## Layout

- Files: `track-points/<decade>s/<season>/track-points-<season>.parquet`; glob `s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/track-points/*/*/track-points-*.parquet` (set `s3_region = 'us-west-2'`, `s3_url_style = 'path'`).
- Column names are NCEI's, upper case. DuckDB is case-insensitive; pandas and Arrow are not.
- Row order: storms contiguous, each in `ISO_TIME` order. Add `ORDER BY SID, ISO_TIME` if order matters to you.
- `ISO_TIME` is a timestamp without time zone, in UTC.

## Join keys

- `SID` to [storm-tracks](../storm-tracks/AGENTS.md) `SID`: many points to one line. Storms with a single distinct position have no line.
- `USA_ATCF_ID` to NHC HURDAT2 and ATCF records. The column documentation gives the format as `B<bb><nn><yyyy>`, but the values in the file are 8 characters, `<bb><nn><yyyy>`, such as `AL041992` (Andrew). "If two (or more) ATCF tracks make up one storm, then the IDs are separated by a colon" (coldoc), but a storm can also carry different IDs on different points (SID 1870242N13338 has AL031870 and AL041870), so collect the distinct values over the storm's points.

  <!-- claim: SELECT USA_ATCF_ID FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/track-points/*/*/track-points-*.parquet') WHERE USA_ATCF_ID IS NOT NULL AND NOT regexp_full_match(USA_ATCF_ID, '[A-Z]{2}[0-9]{6}(:[A-Z]{2}[0-9]{6})*') -->
- `(SID, ISO_TIME)` is unique: the build fails if NCEI ever publishes a duplicate.

## CRS

`geometry` is a WKB point in OGC:CRS84 (longitude, latitude), wrapped to -180..180. `LON` is NCEI's longitude, kept continuous along a track, so it exceeds 180 for tracks east of the antimeridian. Degrees are not metres: project, or use `ST_Distance_Sphere`. DuckDB spatial's spherical functions assume latitude, longitude axis order unless you run `SET geometry_always_xy = true;` (required from DuckDB 2.0), after which they read this file's longitude, latitude order. The agency columns (`USA_LAT`, `TOKYO_LON`, ...) are each agency's own position, which can differ from `LAT`/`LON` by tens of kilometres.

<!-- claim: SELECT 1 FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/track-points/*/*/track-points-*.parquet') WHERE bbox.xmin < -180 OR bbox.xmax > 180 -->

## Quirks

1. **Provisional data.** `TRACK_TYPE` `PROVISIONAL` is "Real time data ... that will be replaced when reanalysis of the storm is performed. (Usually within 2 years of the storm's occurence)". `US-PROVISIONAL` means the USA columns and IBTrACS's combined values (position, NATURE, LANDFALL, STORM_SPEED) are provisional while other agencies' columns are best track. `USA_AGENCY` values `tcvitals`, `tcvightals` and `tcgp` also "INDICATE THAT THE DATA ARE PRELIMINARY". Find the provisional seasons now:

   ```sql
   INSTALL httpfs; LOAD httpfs;
   SELECT id AS season, "ibtracs:provisional_rows" AS provisional_rows, "table:row_count" AS rows
   FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/track-points/items.parquet')
   WHERE "ibtracs:provisional_rows" > 0 ORDER BY id;
   ```

2. **Counting storms.** Count distinct `SID` over `TRACK_TYPE IN ('main', 'PROVISIONAL', 'US-PROVISIONAL')`. NCEI: "When counting storms, users should ignore spurs in the TRACK_TYPE variable, since these can be numerous (especially in early years ...) and could cause overcounts" (tech 6.8). Tropical depressions and subtropical storms are reported unevenly between agencies and decades (tech 5.3); filter on intensity or `NATURE` to the class you mean.
3. **Interpolated rows.** Positions are interpolated to 3-hourly. The first character of `IFLAG` is the USA agency's flag: `O` original, `P` position interpolated, `I` intensity interpolated, `V` some values filled, `_` no report. Sums over time steps (ACE, PDI) on 3-hourly rows need the adjustment NCEI describes (tech 6.5), or keep only 6-hourly synoptic times:

   ```sql
   INSTALL httpfs; LOAD httpfs;
   -- Accumulated cyclone energy of the 2005 North Atlantic season, 6-hourly synoptic times, 1e4 kt^2
   SELECT round(sum(USA_WIND * USA_WIND) / 1e4, 1) AS ace
   FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/track-points/2000s/2005/track-points-2005.parquet')
   WHERE BASIN = 'NA' AND USA_WIND >= 35 AND hour(ISO_TIME) IN (0, 6, 12, 18) AND minute(ISO_TIME) = 0
     AND TRACK_TYPE = 'main' AND NATURE IN ('TS', 'SS');
   ```

4. **Wind averaging.** `WMO_WIND` is the responsible agency's wind with "NO adjustment ... for differences in wind speed averaging periods" (coldoc): 1-minute for NHC, 3-minute for New Delhi, 10-minute for Tokyo, La Réunion, BoM, Nadi and Wellington. `USA_WIND` (1-minute) is the most uniform global column but is missing for many early storms. `USA_SSHS` is derived from `USA_WIND`; codes -5 to -1 are not hurricane categories.
5. **`BASIN` and `SUBBASIN` are per position.** A storm can change basin. `BASIN = 'NA'` is the North Atlantic. `SUBBASIN = 'MM'` means "missing - no sub basin for this basin".
6. **Season.** `SEASON` is the season NCEI assigns, usually the year the storm began; in the Southern Hemisphere "storms after July 1 are classified with the following year" (tech, appendix A), and a storm that starts in the last days of December can be in the next season too (BOLAVEN, `2017364N07138`, began on 2017-12-29 and is in 2018). Filter on `SEASON`, not on the year of the first position, to find a storm's file; use `year(ISO_TIME)` for calendar years.
7. **`LANDFALL` is a distance.** "=0 -- Landfall within 3 hours. >0 -- No landfall within next 3 hours" (coldoc). It is NULL on the last point of a track, and only there.

   <!-- claim: SELECT SID FROM (SELECT SID, ISO_TIME, LANDFALL, max(ISO_TIME) OVER (PARTITION BY SID) AS last FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/track-points/2020s/2024/track-points-2024.parquet')) WHERE (LANDFALL IS NULL) <> (ISO_TIME = last) -->
8. **Early storms are duplicated.** "Some early (pre-1950) storms were not correctly matched, so the number of storms in the record is artificially high" ([product page](https://www.ncei.noaa.gov/products/international-best-track-archive)).
9. **Opaque columns.** The column documentation gives no code list for `NADI_CAT`, and no description for `NEWDELHI_CI`, `NEWDELHI_DP`, `BOM_TNUM` and `BOM_CI` beyond the name and unit; this catalog says so in `table:columns` rather than guess. `REUNION_R64_*` and `TD9636_PRES` hold no values; the claim check below fails as soon as NCEI fills them. Count them yourself:

   <!-- claim: SELECT 1 FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/track-points/*/*/track-points-*.parquet') WHERE REUNION_R64_NE IS NOT NULL OR REUNION_R64_SE IS NOT NULL OR REUNION_R64_SW IS NOT NULL OR REUNION_R64_NW IS NOT NULL OR TD9636_PRES IS NOT NULL LIMIT 1 -->

   ```sql
   INSTALL httpfs; LOAD httpfs;
   SET s3_region = 'us-west-2'; SET s3_url_style = 'path';
   SELECT count(REUNION_R64_NE) + count(REUNION_R64_SE) + count(REUNION_R64_SW) + count(REUNION_R64_NW) AS reunion_r64,
          count(TD9636_PRES) AS td9636_pres
   FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/track-points/*/*/track-points-*.parquet');
   ```

## Recipes

The 10 storms with the lowest central pressure reported by a WMO agency, best tracks only, with the basin and agency at that minimum:

```sql
INSTALL httpfs; LOAD httpfs;
SET s3_region = 'us-west-2'; SET s3_url_style = 'path';
SELECT any_value(NAME) AS name, any_value(SEASON) AS season, min(WMO_PRES) AS min_pres_mb,
       arg_min(BASIN, WMO_PRES) AS basin, arg_min(WMO_AGENCY, WMO_PRES) AS agency
FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/track-points/*/*/track-points-*.parquet')
WHERE TRACK_TYPE = 'main' AND WMO_PRES IS NOT NULL
GROUP BY SID ORDER BY min_pres_mb LIMIT 10;
```

Agencies disagree: Tokyo and the US agency on the same western Pacific typhoon, at the same time steps:

```sql
INSTALL httpfs; LOAD httpfs;
SELECT ISO_TIME, USA_WIND AS jtwc_1min_kt, TOKYO_WIND AS jma_10min_kt, CMA_WIND AS cma_2min_kt, HKO_WIND AS hko_10min_kt
FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/track-points/2010s/2013/track-points-2013.parquet')
WHERE NAME = 'HAIYAN' AND TOKYO_WIND IS NOT NULL
ORDER BY USA_WIND DESC NULLS LAST LIMIT 5;
```

Storm points within 200 km of a place (Miami), with the storm's line from storm-tracks:

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SET geometry_always_xy = true;
SELECT p.SID, p.NAME, max(p.USA_WIND) AS max_wind_near_kt, any_value(t.USA_SSHS_MAX) AS lifetime_peak_sshs
FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/track-points/1990s/1992/track-points-1992.parquet') p
JOIN read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/storm-tracks/1990s/1992/storm-tracks-1992.parquet') t USING (SID)
WHERE ST_Distance_Sphere(p.geometry, ST_Point(-80.19, 25.76)) < 200000
GROUP BY p.SID, p.NAME;
```

## Related collections

- [storm-tracks](../storm-tracks/AGENTS.md): one row per storm, derived from these points.

## Provenance

Built by `tools/build.py` from `ibtracs.ALL.list.v04r01.csv`. The build fails if NCEI's header changes, if a `(SID, ISO_TIME)` pair repeats, if a numeric column holds a value that does not parse, or if any row lacks `SID`, `SEASON`, `ISO_TIME` or a position. The collection asset `source` records the CSV's size and sha256; `ibtracs:source_updated` its `Last-Modified`.
