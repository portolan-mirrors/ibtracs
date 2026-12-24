# IBTrACS track points: storm positions with every agency's report

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/ibtracs/track-points/collection.json) · [Source repository](https://github.com/portolan-mirrors/ibtracs) · [Report a problem](https://github.com/portolan-mirrors/ibtracs/issues) · [Hosting repository](https://source.coop/portolan-mirrors/ibtracs)

Every position of every tropical cyclone in [IBTrACS v04r01](https://www.ncei.noaa.gov/products/international-best-track-archive), the global best track archive that NOAA NCEI compiles from the WMO regional centres and other agencies. A row is one storm (`SID`) at one time (`ISO_TIME`, UTC). The row carries IBTrACS's combined position and storm type, the official wind and pressure of the WMO agency responsible for that ocean, and, side by side, what each source agency reported: the US agencies (`USA_*`), JMA Tokyo (`TOKYO_*`), CMA, Hong Kong, KMA, IMD New Delhi, La Réunion, the Australian Bureau of Meteorology, Nadi, Wellington, and four historical datasets. The record starts in the 1840s and runs to storms active this week; read the collection `extent` for the exact span and `table:row_count` for the size.

Most positions are 3-hourly. NCEI interpolates the agencies' 6-hourly reports "to 3 hourly positions using splines", and other parameters linearly ([technical details](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/doc/IBTrACS_version4r01_Technical_Details.pdf), section 6.6-6.7); `IFLAG` says which values were reported and which were filled. The WMO columns are never interpolated.

Use it for storm climatology, exposure of a coastline to storm passages, or to compare agencies. Per-storm questions (how strong did it get, where did it form) are quicker in [storm-tracks](../storm-tracks/README.md). Read [AGENTS.md](./AGENTS.md) before you count or average anything.

## Files

One GeoParquet 2.0 file (zstd, with a `bbox` covering column) per season, grouped by decade:

`https://data.source.coop/portolan-mirrors/ibtracs/track-points/<decade>s/<season>/track-points-<season>.parquet`

Within a file, each storm's rows are contiguous and in time order, and storms are ordered along a Hilbert curve through their mean position. `track-points.pmtiles` holds the positions as vector tiles (layer `track_points`, a subset of the columns) for the map styles: Saffir-Simpson category (default), WMO wind, track type, and storm nature. `items.parquet` lists the season items.

## Quick start

The positions of Hurricane Katrina (2005) and its peak US wind (DuckDB):

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SELECT ISO_TIME, LAT, LON, USA_WIND, USA_PRES, USA_SSHS, DIST2LAND
FROM read_parquet('https://data.source.coop/portolan-mirrors/ibtracs/track-points/2000s/2005/track-points-2005.parquet')
WHERE NAME = 'KATRINA' AND BASIN = 'NA'
ORDER BY USA_WIND DESC NULLS LAST LIMIT 5;
```

Storms with a position at category 3 or above within 3 hours of land (by IBTrACS's land mask, not an official landfall record), per season and basin since 1980, the 10 most recent groups, through the bucket listing:

```sql
INSTALL httpfs; LOAD httpfs;
SET s3_region = 'us-west-2'; SET s3_url_style = 'path';
SELECT SEASON, BASIN, count(DISTINCT SID) AS storms
FROM read_parquet('s3://us-west-2.opendata.source.coop/portolan-mirrors/ibtracs/track-points/*/*/track-points-*.parquet')
WHERE SEASON >= 1980 AND LANDFALL = 0 AND USA_SSHS >= 3
  AND TRACK_TYPE IN ('main', 'PROVISIONAL', 'US-PROVISIONAL')
GROUP BY ALL ORDER BY SEASON DESC, storms DESC LIMIT 10;
```

Python, one season with GeoPandas:

```python
import fsspec
import geopandas as gpd

url = "https://data.source.coop/portolan-mirrors/ibtracs/track-points/2020s/2024/track-points-2024.parquet"
gdf = gpd.read_parquet(url, filesystem=fsspec.filesystem("https"))
print(gdf.groupby("BASIN").SID.nunique())
```

## Known limitations

- Provisional tracks (`TRACK_TYPE` `PROVISIONAL`, `US-PROVISIONAL`) are real-time data: positions, intensities and even whether a storm exists can change after reanalysis. `ibtracs:provisional_seasons` on the collection lists the seasons that hold them.
- Spur tracks (`spur-*`) are alternate positions or merging systems; leave them out of storm counts.
- Early records are incomplete and duplicated: storms before the satellite era were missed, and before about 1930 the same storm can appear under different SIDs from different source datasets (technical details, sections 5.3 and 6.9).
- Wind speeds mix averaging periods and agency practice; NCEI's qualitative intensity uncertainty is ±10 kt in most basins since 2000 and ±20 to ±30 kt before the late 1970s (technical details, Table 1). Position uncertainty is about 30-40 km for weak storms and 10-15 km for strong ones (Table 2).
- Missing values are NULL. NCEI's CSV leaves them blank.

## Schema

Descriptions condense NCEI's [column documentation](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/doc/IBTrACS_v04r01_column_documentation.pdf); `table:columns` in `collection.json` holds the full text.

<!-- columns:begin -->
| Column | Type | Meaning |
|---|---|---|
| `SID` | string | Storm identifier, assigned by the IBTrACS algorithm. Unique per storm track; the join key between track points and storm tracks. |
| `SEASON` | int32 | Season (year) NCEI assigns the storm, usually the year it began. Southern Hemisphere storms that begin after 1 July are classified with the following year, ... |
| `NUMBER` | int32 | The cardinal number of the system for that season. The count includes all basins, so it is not continuous within one basin. |
| `BASIN` | string | Basin of the current position: NA North Atlantic, EP Eastern North Pacific, WP Western North Pacific, NI North Indian, SI South Indian, SP Southern Pacific, ... |
| `SUBBASIN` | string | Sub-basin of the current position: MM missing or no sub-basin for this basin (the documentation says none are provided for WP and SI), CS Caribbean Sea, GM ... |
| `NAME` | string | Name provided by the agency. IBTrACS ignores most names that include digits or abbreviations. UNNAMED when no agency gave a name, so a name alone is not a ... |
| `ISO_TIME` | timestamp | Time of the position, UTC. Stored here as a timestamp parsed from NCEI's YYYY-MM-DD HH:mm:ss text. The documentation says most points are provided at 6-hour ... |
| `NATURE` | string | Combined storm type, assigned from all available storm types: DS disturbance, TS tropical, ET extratropical, SS subtropical, NR not reported, MX mixture ... |
| `LAT` | double | Mean position latitude, degrees north (a combination of the available agency positions). |
| `LON` | double | Mean position longitude, degrees east, exactly as NCEI publishes it. NCEI keeps a track continuous across the antimeridian, so values run past 180 (up to ... |
| `WMO_WIND` | double | Maximum sustained wind speed from the WMO agency responsible for the current location, knots. No adjustment is made for differences in wind speed averaging ... |
| `WMO_PRES` | double | Minimum central pressure from the responsible WMO agency, mb. |
| `WMO_AGENCY` | string | The agency responsible for the basin as currently listed. Many agencies did not accept official WMO responsibility until relatively recently (for example La ... |
| `TRACK_TYPE` | string | Track type. main: primary track of a storm system, has had some reanalysis. spur-*: usually short-lived tracks associated with a main track, often alternate ... |
| `DIST2LAND` | double | Distance to land from the current position, km. The land dataset includes all continents and any islands larger than 1400 km2. |
| `LANDFALL` | double | Nearest distance to land within the next timestep (usually 3 hours), km. 0 means landfall within 3 hours; above 0 means no landfall within the next 3 hours. ... |
| `IFLAG` | string | Interpolation flag, 15 characters, one per source in this order: 1 USA agency, 2 Tokyo, 3 CMA, 4 HKO, 5 KMA, 6 NewDelhi, 7 Reunion, 8 BoM, 9 Nadi, 10 ... |
| `USA_AGENCY` | string | The US agency file providing the USA_* values, chosen by priority: HURDAT_ATL, HURDAT_EPA, ATCF (NA and EP only), JTWC_WP, JTWC_IO, JTWC_EP, JTWC_CP, ... |
| `USA_ATCF_ID` | string | ATCF ID assigned by US agencies, documented as B<bb><nn><yyyy> (basin, storm number, year); the values in the file are the 8 characters <bb><nn><yyyy>, for ... |
| `USA_LAT` | double | Latitude reported by the US agency named in USA_AGENCY (NHC, CPHC or JTWC), degrees north. |
| `USA_LON` | double | Longitude reported by the US agency named in USA_AGENCY (NHC, CPHC or JTWC), degrees east. |
| `USA_RECORD` | string | Record identifier: C closest approach to a coast, not followed by a landfall; G genesis; I intensity peak in both pressure and wind; L landfall (centre ... |
| `USA_STATUS` | string | Status of system: DB disturbance, TD tropical depression, TS tropical storm, TY typhoon, ST super typhoon, TC tropical cyclone, HU or HR hurricane, SD ... |
| `USA_WIND` | double | Maximum sustained wind speed from the US agency, knots, 0 to 300 (1-minute mean). |
| `USA_PRES` | double | Minimum sea level pressure from the US agency, mb, 850 to 1050. |
| `USA_SSHS` | int32 | Saffir-Simpson Hurricane Scale information from the US agency 1-minute wind: -5 unknown [XX]; -4 post-tropical [EX, ET, PT]; -3 miscellaneous disturbances ... |
| `USA_R34_NE` | double | 34 kt wind radii maximum extent in the northeastern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R34_SE` | double | 34 kt wind radii maximum extent in the southeastern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R34_SW` | double | 34 kt wind radii maximum extent in the southwestern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R34_NW` | double | 34 kt wind radii maximum extent in the northwestern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R50_NE` | double | 50 kt wind radii maximum extent in the northeastern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R50_SE` | double | 50 kt wind radii maximum extent in the southeastern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R50_SW` | double | 50 kt wind radii maximum extent in the southwestern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R50_NW` | double | 50 kt wind radii maximum extent in the northwestern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R64_NE` | double | 64 kt wind radii maximum extent in the northeastern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R64_SE` | double | 64 kt wind radii maximum extent in the southeastern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R64_SW` | double | 64 kt wind radii maximum extent in the southwestern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_R64_NW` | double | 64 kt wind radii maximum extent in the northwestern quadrant, nmile, from the US agency named in USA_AGENCY (NHC, CPHC or JTWC). |
| `USA_POCI` | double | Pressure of the last closed isobar, mb, 900 to 1050. Not best-tracked (not reanalysed). |
| `USA_ROCI` | double | Radius of the last closed isobar, nmile, 0 to 999. Not best-tracked (not reanalysed). |
| `USA_RMW` | double | Radius of maximum winds, nmile, 0 to 999. Only best-tracked for NHC in 2021 and later and for some historical Atlantic storms near US landfall; not ... |
| `USA_EYE` | double | Eye diameter, nmile, 0 to 120. Not best-tracked (not reanalysed). |
| `TOKYO_LAT` | double | Latitude reported by RSMC Tokyo, operated by the Japan Meteorological Agency (JMA), degrees north. |
| `TOKYO_LON` | double | Longitude reported by RSMC Tokyo, operated by the Japan Meteorological Agency (JMA), degrees east. |
| `TOKYO_GRADE` | int32 | JMA grade: 1 not used; 2 tropical depression (TD); 3 tropical storm (TS); 4 severe tropical storm (STS); 5 typhoon (TY); 6 extratropical cyclone (L); 7 just ... |
| `TOKYO_WIND` | double | Maximum sustained wind speed reported by RSMC Tokyo, operated by the Japan Meteorological Agency (JMA), knots (10-minute averaging period). Not directly ... |
| `TOKYO_PRES` | double | Central pressure reported by RSMC Tokyo, operated by the Japan Meteorological Agency (JMA), mb. |
| `TOKYO_R50_DIR` | int32 | Direction of the longest 50 kt wind radius. Codes: 1 northeast, 2 east, 3 southeast, 4 south, 5 southwest, 6 west, 7 northwest, 8 north, 9 symmetric circle. |
| `TOKYO_R50_LONG` | double | The longest radius of 50 kt winds or greater, nmile (JMA). |
| `TOKYO_R50_SHORT` | double | The shortest radius of 50 kt winds or greater, nmile (JMA). |
| `TOKYO_R30_DIR` | int32 | Direction of the longest 30 kt wind radius. Codes: 1 northeast, 2 east, 3 southeast, 4 south, 5 southwest, 6 west, 7 northwest, 8 north, 9 symmetric circle. |
| `TOKYO_R30_LONG` | double | The longest radius of 30 kt winds or greater, nmile (JMA). |
| `TOKYO_R30_SHORT` | double | The shortest radius of 30 kt winds or greater, nmile (JMA). |
| `TOKYO_LAND` | int32 | JMA indicator of landfall or passage: landfall or passage over the Japanese islands occurred within one hour after the time of the analysis with this indicator. |
| `CMA_LAT` | double | Latitude reported by the China Meteorological Administration (CMA) Shanghai Typhoon Institute, degrees north. |
| `CMA_LON` | double | Longitude reported by the China Meteorological Administration (CMA) Shanghai Typhoon Institute, degrees east. |
| `CMA_CAT` | int32 | Intensity category under the Chinese National Standard for Grade of Tropical Cyclones (used since 15 June 2006): 0 weaker than tropical depression or ... |
| `CMA_WIND` | double | Two-minute mean maximum sustained wind near the centre, converted to knots from m/s. A value of 17 knots (originally 9 m/s) means the wind was under 10 m/s. |
| `CMA_PRES` | double | Minimum pressure near the centre, hPa (mb). |
| `HKO_LAT` | double | Latitude reported by the Hong Kong Observatory (HKO), degrees north. |
| `HKO_LON` | double | Longitude reported by the Hong Kong Observatory (HKO), degrees east. |
| `HKO_CAT` | string | HKO storm type (seven types since 2009): LW low (<22 kt), TD tropical depression (22-33 kt), TS tropical storm (34-47 kt), STS severe tropical storm (48-63 ... |
| `HKO_WIND` | double | Maximum sustained wind speed reported by the Hong Kong Observatory (HKO), knots (10-minute averaging period). Not directly comparable with other agencies' ... |
| `HKO_PRES` | double | Central pressure reported by the Hong Kong Observatory (HKO), mb. |
| `KMA_LAT` | double | Latitude reported by the Korea Meteorological Administration (KMA), degrees north. |
| `KMA_LON` | double | Longitude reported by the Korea Meteorological Administration (KMA), degrees east. |
| `KMA_CAT` | string | KMA category: TD tropical depression (>14 m/s), TS tropical storm (17-25 m/s), STS severe tropical storm (25-33 m/s), TY typhoon (33 m/s or higher), L ... |
| `KMA_WIND` | double | Maximum sustained wind speed around the centre, converted to knots from m/s (10-minute mean). |
| `KMA_PRES` | double | Central pressure, hPa, at 2 hPa intervals at or above 990 hPa and 5 hPa below. |
| `KMA_R50_DIR` | double | Direction of the shortest 25 m/s wind radius, degrees (as the column documentation states). |
| `KMA_R50_LONG` | double | The longest radius of 25 m/s winds or greater, nmile. |
| `KMA_R50_SHORT` | double | The shortest radius of 25 m/s winds or greater, nmile. |
| `KMA_R30_DIR` | double | Direction of the shortest 15 m/s wind radius, degrees (as the column documentation states). |
| `KMA_R30_LONG` | double | The longest radius of 15 m/s winds or greater, nmile. |
| `KMA_R30_SHORT` | double | The shortest radius of 15 m/s winds or greater, nmile. |
| `NEWDELHI_LAT` | double | Latitude reported by RSMC New Delhi, operated by the India Meteorological Department (IMD), degrees north. |
| `NEWDELHI_LON` | double | Longitude reported by RSMC New Delhi, operated by the India Meteorological Department (IMD), degrees east. |
| `NEWDELHI_GRADE` | string | IMD type of disturbance: low pressure area (W<17 kt); D depression (17<=W<28); DD deep depression (28<=W<34); CS cyclonic storm (34<=W<48); SCS severe ... |
| `NEWDELHI_WIND` | double | Maximum sustained wind speed reported by RSMC New Delhi, operated by the India Meteorological Department (IMD), knots (3-minute averaging period). Not ... |
| `NEWDELHI_PRES` | double | Central pressure reported by RSMC New Delhi, operated by the India Meteorological Department (IMD), mb. |
| `NEWDELHI_CI` | double | IMD Dvorak current intensity (CI) number. The column documentation gives no further description. |
| `NEWDELHI_DP` | double | IMD pressure value, mb. The column documentation gives no description beyond the unit. |
| `NEWDELHI_POCI` | double | IMD pressure of the outermost closed isobar, mb. |
| `REUNION_LAT` | double | Latitude reported by RSMC La Reunion, operated by Meteo-France, degrees north. |
| `REUNION_LON` | double | Longitude reported by RSMC La Reunion, operated by Meteo-France, degrees east. |
| `REUNION_TYPE` | int32 | La Reunion system type: 1 tropics, disturbance (no closed isobars); 2 <34 kt (<17 m/s) winds and at least one closed isobar; 3 34-63 kt (17-32 m/s); 4 >63 ... |
| `REUNION_WIND` | double | Maximum sustained wind speed reported by RSMC La Reunion, operated by Meteo-France, knots (10-minute mean). Not directly comparable with other agencies' winds. |
| `REUNION_PRES` | double | Central pressure reported by RSMC La Reunion, operated by Meteo-France, mb. |
| `REUNION_TNUM` | double | Dvorak T-number (La Reunion). |
| `REUNION_CI` | double | Dvorak CI-number (La Reunion). |
| `REUNION_RMW` | double | Radius of maximum winds, nmile (La Reunion). |
| `REUNION_R34_NE` | double | 34 kt wind radii maximum extent in the northeastern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R34_SE` | double | 34 kt wind radii maximum extent in the southeastern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R34_SW` | double | 34 kt wind radii maximum extent in the southwestern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R34_NW` | double | 34 kt wind radii maximum extent in the northwestern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R50_NE` | double | 50 kt wind radii maximum extent in the northeastern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R50_SE` | double | 50 kt wind radii maximum extent in the southeastern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R50_SW` | double | 50 kt wind radii maximum extent in the southwestern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R50_NW` | double | 50 kt wind radii maximum extent in the northwestern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R64_NE` | double | 64 kt wind radii maximum extent in the northeastern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R64_SE` | double | 64 kt wind radii maximum extent in the southeastern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R64_SW` | double | 64 kt wind radii maximum extent in the southwestern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `REUNION_R64_NW` | double | 64 kt wind radii maximum extent in the northwestern quadrant, nmile, from RSMC La Reunion, operated by Meteo-France. |
| `BOM_LAT` | double | Latitude reported by the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane), degrees north. |
| `BOM_LON` | double | Longitude reported by the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane), degrees east. |
| `BOM_TYPE` | int32 | BoM ADAM type code at the time of the observation: NULL unknown; 10 tropics, disturbance (no closed isobars); 20 <34 kt (17 m/s) winds and at least one ... |
| `BOM_WIND` | double | Estimated maximum mean wind around the cyclone, in the vicinity of the centre, knots (10-minute mean). |
| `BOM_PRES` | double | Central pressure of the cyclone, mb. |
| `BOM_TNUM` | double | Dvorak T-number (BoM). The column documentation gives no further description. |
| `BOM_CI` | double | Dvorak CI-number (BoM). The column documentation gives no further description. |
| `BOM_RMW` | double | Mean radius from the system centre of the maximum mean wind, nmile. |
| `BOM_R34_NE` | double | 34 kt wind radii maximum extent in the northeastern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R34_SE` | double | 34 kt wind radii maximum extent in the southeastern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R34_SW` | double | 34 kt wind radii maximum extent in the southwestern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R34_NW` | double | 34 kt wind radii maximum extent in the northwestern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R50_NE` | double | 50 kt wind radii maximum extent in the northeastern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R50_SE` | double | 50 kt wind radii maximum extent in the southeastern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R50_SW` | double | 50 kt wind radii maximum extent in the southwestern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R50_NW` | double | 50 kt wind radii maximum extent in the northwestern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R64_NE` | double | 64 kt wind radii maximum extent in the northeastern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R64_SE` | double | 64 kt wind radii maximum extent in the southeastern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R64_SW` | double | 64 kt wind radii maximum extent in the southwestern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_R64_NW` | double | 64 kt wind radii maximum extent in the northwestern quadrant, nmile, from the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane). |
| `BOM_ROCI` | double | Estimated mean radius of the outermost closed isobar (1 hPa spacing), nmile. |
| `BOM_POCI` | double | Environmental pressure in which the cyclone is embedded, mb. |
| `BOM_EYE` | double | Mean radius of the cyclone eye, nmile. |
| `BOM_POS_METHOD` | int32 | BoM ADAM code for how the centre position was derived: NULL unknown; 1 no sat, no rad, no obs; 2 no sat, no rad, obs only; 3 sat IR/Vis, no clear eye; 4 sat ... |
| `BOM_PRES_METHOD` | int32 | BoM ADAM code for how central pressure was derived: NULL unknown or N/A; 1 aircraft or dropsonde observation; 2 over-water observation (for example buoy); 3 ... |
| `NADI_LAT` | double | Latitude reported by RSMC Nadi, operated by the Fiji Meteorological Service, degrees north. |
| `NADI_LON` | double | Longitude reported by RSMC Nadi, operated by the Fiji Meteorological Service, degrees east. |
| `NADI_CAT` | int32 | Nadi assigned category. The column documentation lists no code values. |
| `NADI_WIND` | double | Maximum sustained wind speed reported by RSMC Nadi, operated by the Fiji Meteorological Service, knots (10-minute averaging period). Not directly comparable ... |
| `NADI_PRES` | double | Central pressure reported by RSMC Nadi, operated by the Fiji Meteorological Service, mb. |
| `WELLINGTON_LAT` | double | Latitude reported by TCWC Wellington, operated by the New Zealand MetService, degrees north. |
| `WELLINGTON_LON` | double | Longitude reported by TCWC Wellington, operated by the New Zealand MetService, degrees east. |
| `WELLINGTON_WIND` | double | Maximum sustained wind speed reported by TCWC Wellington, operated by the New Zealand MetService, knots (10-minute averaging period). Not directly ... |
| `WELLINGTON_PRES` | double | Central pressure reported by TCWC Wellington, operated by the New Zealand MetService, mb. |
| `DS824_LAT` | double | Latitude reported by dataset 824 of the NCAR/UCAR Research Data Archive (storms 1877 to 1980), degrees north. |
| `DS824_LON` | double | Longitude reported by dataset 824 of the NCAR/UCAR Research Data Archive (storms 1877 to 1980), degrees east. |
| `DS824_STAGE` | string | ds824 stage: TC tropical cyclone. |
| `DS824_WIND` | double | Maximum sustained wind speed reported by dataset 824 of the NCAR/UCAR Research Data Archive (storms 1877 to 1980), knots (1-minute averaging period). Not ... |
| `DS824_PRES` | double | Central pressure reported by dataset 824 of the NCAR/UCAR Research Data Archive (storms 1877 to 1980), mb. |
| `TD9636_LAT` | double | Latitude reported by NCEI tape deck TD9636 (outside the North Atlantic, before 1980), degrees north. |
| `TD9636_LON` | double | Longitude reported by NCEI tape deck TD9636 (outside the North Atlantic, before 1980), degrees east. |
| `TD9636_STAGE` | int32 | TD9636 stage, an estimate of the highest winds at the time (for some early years the whole storm was coded with its highest stage): 0 tropical disturbance ... |
| `TD9636_WIND` | double | Estimated highest wind speed at the time indicated, knots (1-minute). These estimates are subjective and must be interpreted with caution. |
| `TD9636_PRES` | double | Central pressure reported by NCEI tape deck TD9636 (outside the North Atlantic, before 1980), mb. |
| `TD9635_LAT` | double | Latitude reported by NCEI dataset TD9635, degrees north. |
| `TD9635_LON` | double | Longitude reported by NCEI dataset TD9635, degrees east. |
| `TD9635_WIND` | double | Maximum sustained wind speed reported by NCEI dataset TD9635, knots (1-minute averaging period). Not directly comparable with other agencies' winds. |
| `TD9635_PRES` | double | Central pressure reported by NCEI dataset TD9635, mb. |
| `TD9635_ROCI` | double | Size (radius of system), nmile (TD9635). |
| `NEUMANN_LAT` | double | Latitude reported by the C. Neumann Southern Hemisphere dataset, degrees north. |
| `NEUMANN_LON` | double | Longitude reported by the C. Neumann Southern Hemisphere dataset, degrees east. |
| `NEUMANN_CLASS` | string | Neumann class: EX extratropical, TC tropical, MM missing. |
| `NEUMANN_WIND` | double | Maximum sustained wind speed reported by the C. Neumann Southern Hemisphere dataset, knots (1-minute averaging period). Not directly comparable with other ... |
| `NEUMANN_PRES` | double | Central pressure reported by the C. Neumann Southern Hemisphere dataset, mb. |
| `MLC_LAT` | double | Latitude reported by the M. Chenoweth North Atlantic historic dataset, degrees north. |
| `MLC_LON` | double | Longitude reported by the M. Chenoweth North Atlantic historic dataset, degrees east. |
| `MLC_CLASS` | string | Chenoweth storm classification: EX extratropical, HU hurricane, LO low, MH major hurricane, SD subtropical depression, SS subtropical storm, TD tropical ... |
| `MLC_WIND` | double | Maximum sustained wind speed reported by the M. Chenoweth North Atlantic historic dataset, knots (1-minute averaging period). Not directly comparable with ... |
| `MLC_PRES` | double | Central pressure reported by the M. Chenoweth North Atlantic historic dataset, mb. |
| `USA_GUST` | double | Gust reported by the USA_AGENCY, knots. |
| `BOM_GUST` | double | Estimated maximum wind gust around the cyclone, in the vicinity of the centre, open-terrain estimate, knots. |
| `BOM_GUST_PER` | double | Period of the gust, seconds. Only used when data arrive in WMO format not based on 3-second gusts; all Australian data should be 3-second gusts. |
| `REUNION_GUST` | double | Maximum wind gust, knots (La Reunion). |
| `REUNION_GUST_PER` | double | Gust period, seconds (La Reunion). |
| `USA_SEAHGT` | double | Wave height for the radii given in USA_SEARAD_*, ft. |
| `USA_SEARAD_NE` | double | Radial extent of seas (as defined in USA_SEAHGT) from the storm centre to the northeast, nmile. |
| `USA_SEARAD_SE` | double | Radial extent of seas (as defined in USA_SEAHGT) from the storm centre to the southeast, nmile. |
| `USA_SEARAD_SW` | double | Radial extent of seas (as defined in USA_SEAHGT) from the storm centre to the southwest, nmile. |
| `USA_SEARAD_NW` | double | Radial extent of seas (as defined in USA_SEAHGT) from the storm centre to the northwest, nmile. |
| `STORM_SPEED` | double | Translation speed of the system, calculated from the LAT and LON positions, knots. |
| `STORM_DIR` | double | Translation direction of the system, calculated from LAT and LON: the direction it is moving toward, degrees east of north (0-360), rounded to 5 degree ... |
| `geometry` | geometry | Point at (LON wrapped to -180..180, LAT), WKB, OGC:CRS84. Added by this mirror. |
| `bbox` | struct | Bounding box of the geometry (xmin, ymin, xmax, ymax), the GeoParquet 1.1 covering column; filter on it to skip row groups. Added by this mirror. |
<!-- columns:end -->

## License

License: US public domain. Works of the US Government are not subject to copyright ([17 U.S.C. 105](https://www.law.cornell.edu/uscode/text/17/105)); `license` is `other` in `collection.json` because SPDX has no identifier for it. NCEI asks users to cite [doi:10.25921/82ty-9e16](https://doi.org/10.25921/82ty-9e16) and Knapp et al. (2010), [doi:10.1175/2009BAMS2755.1](https://doi.org/10.1175/2009BAMS2755.1).

## Provenance

Producer: NOAA NCEI. Converted from [ibtracs.ALL.list.v04r01.csv](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/) by `tools/build.py` in the [source repository](https://github.com/portolan-mirrors/ibtracs): blank cells become NULL, numeric columns are typed, `ISO_TIME` is parsed as a UTC timestamp, and `geometry` and `bbox` are added. No row is dropped and no value is changed. The source asset in `collection.json` records the size and sha256 of the CSV the last sync read.
