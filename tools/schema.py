"""The IBTrACS v04r01 CSV schema: column order, the type each column is stored
as, and the meaning NCEI documents for it.

Every description below is taken from NCEI's "IBTrACS v04r01 column
documentation" (dated 2025-09-23) or from section and appendix text of the
"IBTrACS version 4r01 Technical Details" document. Both are linked from
https://www.ncei.noaa.gov/products/international-best-track-archive. Where a
column has no description in either document, the description says so rather
than guessing.

The build fails if the CSV header differs from COLUMNS, so an upstream schema
change stops the sync instead of shifting values into the wrong columns.
"""
from __future__ import annotations

DOC_URL = (
    "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/"
    "v04r01/doc/IBTrACS_v04r01_column_documentation.pdf"
)
TECH_URL = (
    "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/"
    "v04r01/doc/IBTrACS_version4r01_Technical_Details.pdf"
)

# Source agencies and datasets, in CSV order, with the wind averaging period
# the column documentation gives for each one's _WIND column.
AGENCIES = {
    "USA": ("the US agency named in USA_AGENCY (NHC, CPHC or JTWC)", "1-minute mean"),
    "TOKYO": ("RSMC Tokyo, operated by the Japan Meteorological Agency (JMA)", "10-minute averaging period"),
    "CMA": ("the China Meteorological Administration (CMA) Shanghai Typhoon Institute", "two-minute mean"),
    "HKO": ("the Hong Kong Observatory (HKO)", "10-minute averaging period"),
    "KMA": ("the Korea Meteorological Administration (KMA)", "10-minute mean"),
    "NEWDELHI": ("RSMC New Delhi, operated by the India Meteorological Department (IMD)", "3-minute averaging period"),
    "REUNION": ("RSMC La Reunion, operated by Meteo-France", "10-minute mean"),
    "BOM": ("the Australian Bureau of Meteorology TCWCs (Perth, Darwin, Brisbane)", "10-minute mean"),
    "NADI": ("RSMC Nadi, operated by the Fiji Meteorological Service", "10-minute averaging period"),
    "WELLINGTON": ("TCWC Wellington, operated by the New Zealand MetService", "10-minute averaging period"),
    "DS824": ("dataset 824 of the NCAR/UCAR Research Data Archive (storms 1877 to 1980)", "1-minute averaging period"),
    "TD9636": ("NCEI tape deck TD9636 (outside the North Atlantic, before 1980)", "1-minute averaging period"),
    "TD9635": ("NCEI dataset TD9635", "1-minute averaging period"),
    "NEUMANN": ("the C. Neumann Southern Hemisphere dataset", "1-minute averaging period"),
    "MLC": ("the M. Chenoweth North Atlantic historic dataset", "1-minute averaging period"),
}

QUADRANT = {"NE": "northeastern", "SE": "southeastern", "SW": "southwestern", "NW": "northwestern"}

DIRECTION_CODES = (
    "Codes: 1 northeast, 2 east, 3 southeast, 4 south, 5 southwest, 6 west, 7 northwest,"
    " 8 north, 9 symmetric circle."
)

# name -> (type, description). Types: string, int32, double, timestamp.
SPECIFIC: dict[str, tuple[str, str]] = {
    "SID": ("string", "Storm identifier, assigned by the IBTrACS algorithm. Unique per storm track; the join key between track points and storm tracks."),
    "SEASON": ("int32", "Season (year) NCEI assigns the storm, usually the year it began. Southern Hemisphere storms that begin after 1 July are classified with the following year, and a storm that begins in the last days of December can also be in the next season (BOLAVEN, SID 2017364N07138, a Northern Hemisphere storm that began on 2017-12-29, is in season 2018). Also the partition key."),
    "NUMBER": ("int32", "The cardinal number of the system for that season. The count includes all basins, so it is not continuous within one basin."),
    "BASIN": ("string", "Basin of the current position: NA North Atlantic, EP Eastern North Pacific, WP Western North Pacific, NI North Indian, SI South Indian, SP Southern Pacific, SA South Atlantic, MM missing (should not appear in the final product)."),
    "SUBBASIN": ("string", "Sub-basin of the current position: MM missing or no sub-basin for this basin (the documentation says none are provided for WP and SI), CS Caribbean Sea, GM Gulf of America (also known as Gulf of Mexico), CP Central Pacific, BB Bay of Bengal, AS Arabian Sea, WA Western Australia, EA Eastern Australia. In the file, WA also occurs in BASIN SI, and North Atlantic positions outside CS and GM carry NA, a value the documentation does not list."),
    "NAME": ("string", "Name provided by the agency. IBTrACS ignores most names that include digits or abbreviations. UNNAMED when no agency gave a name, so a name alone is not a unique key."),
    "ISO_TIME": ("timestamp", "Time of the position, UTC. Stored here as a timestamp parsed from NCEI's YYYY-MM-DD HH:mm:ss text. The documentation says most points are provided at 6-hour intervals (the agencies' reports); IBTrACS interpolates them to 3-hourly, so most rows in the file are 3 hours apart, and some agencies give 3-hour points or times of important observations such as landfall."),
    "NATURE": ("string", "Combined storm type, assigned from all available storm types: DS disturbance, TS tropical, ET extratropical, SS subtropical, NR not reported, MX mixture (contradicting nature reports from different agencies)."),
    "LAT": ("double", "Mean position latitude, degrees north (a combination of the available agency positions)."),
    "LON": ("double", "Mean position longitude, degrees east, exactly as NCEI publishes it. NCEI keeps a track continuous across the antimeridian, so values run past 180 (up to about 270). The geometry column holds the same position wrapped to -180..180."),
    "WMO_WIND": ("double", "Maximum sustained wind speed from the WMO agency responsible for the current location, knots. No adjustment is made for differences in wind speed averaging periods: hurdat/atcf (NHC) 1-minute; tokyo 10-minute; newdelhi 3-minute; reunion 10-minute; bom 10-minute; nadi 10-minute; wellington 10-minute. WMO reports are not interpolated."),
    "WMO_PRES": ("double", "Minimum central pressure from the responsible WMO agency, mb."),
    "WMO_AGENCY": ("string", "The agency responsible for the basin as currently listed. Many agencies did not accept official WMO responsibility until relatively recently (for example La Reunion in 1993 or IMD in 1990), so the term is used loosely to describe the currently responsible agency."),
    "TRACK_TYPE": ("string", "Track type. main: primary track of a storm system, has had some reanalysis. spur-*: usually short-lived tracks associated with a main track, often alternate positions at the start of a system; can also be real interactions (Fujiwhara). PROVISIONAL: real-time data that will be replaced when the storm is reanalysed (usually within 2 years). PROVISIONAL_spur: provisional, position cannot be resolved; do not count. US-PROVISIONAL: USA variables are real-time, other centres are best track; USA values and combined storm values will be replaced on reanalysis. US-PROVISIONAL_spur: as US-PROVISIONAL, position cannot be resolved. NCEI advises ignoring spurs when counting storms."),
    "DIST2LAND": ("double", "Distance to land from the current position, km. The land dataset includes all continents and any islands larger than 1400 km2."),
    "LANDFALL": ("double", "Nearest distance to land within the next timestep (usually 3 hours), km. 0 means landfall within 3 hours; above 0 means no landfall within the next 3 hours. Based on the storm centre (LAT, LON), with the same land mask as DIST2LAND. Values under 60 nmile are likely impacted even without landfall."),
    "IFLAG": ("string", "Interpolation flag, 15 characters, one per source in this order: 1 USA agency, 2 Tokyo, 3 CMA, 4 HKO, 5 KMA, 6 NewDelhi, 7 Reunion, 8 BoM, 9 Nadi, 10 Wellington, 11 ds824, 12 TD9636, 13 TD9635, 14 Neumann, 15 M.L. Chenoweth. Values: _ missing report; O original report; P position interpolated (all variables interpolated or filled); I position provided, intensity interpolated or filled; V position and intensity original, some other variables filled."),
    "USA_AGENCY": ("string", "The US agency file providing the USA_* values, chosen by priority: HURDAT_ATL, HURDAT_EPA, ATCF (NA and EP only), JTWC_WP, JTWC_IO, JTWC_EP, JTWC_CP, JTWC_SH, CPHC, then tcvitals, tcvightals and tcgp, which mean the data are preliminary. The documentation writes the names in upper case; the values in the file are lower case (hurdat_atl, jtwc_wp, ...), and the file also holds nhc_working_bt, which the documentation does not list."),
    "USA_ATCF_ID": ("string", "ATCF ID assigned by US agencies, documented as B<bb><nn><yyyy> (basin, storm number, year); the values in the file are the 8 characters <bb><nn><yyyy>, for example AL041992; joins to other US cyclone datasets. Two or more IDs are separated by a colon when several ATCF tracks make up one storm."),
    "USA_RECORD": ("string", "Record identifier: C closest approach to a coast, not followed by a landfall; G genesis; I intensity peak in both pressure and wind; L landfall (centre crossing a coastline); P minimum in central pressure; R additional detail on intensity during rapid changes; S change of status; T additional detail on the track; W maximum sustained wind speed."),
    "USA_STATUS": ("string", "Status of system: DB disturbance, TD tropical depression, TS tropical storm, TY typhoon, ST super typhoon, TC tropical cyclone, HU or HR hurricane, SD subtropical depression, SS subtropical storm, EX extratropical, PT post tropical, IN inland, DS dissipating, LO low, WV tropical wave, ET extrapolated, MD monsoon depression, XX unknown."),
    "USA_WIND": ("double", "Maximum sustained wind speed from the US agency, knots, 0 to 300 (1-minute mean)."),
    "USA_PRES": ("double", "Minimum sea level pressure from the US agency, mb, 850 to 1050."),
    "USA_SSHS": ("int32", "Saffir-Simpson Hurricane Scale information from the US agency 1-minute wind: -5 unknown [XX]; -4 post-tropical [EX, ET, PT]; -3 miscellaneous disturbances [WV, LO, DB, DS, IN, MD]; -2 subtropical [SS, SD]; -1 tropical depression (W<34); 0 tropical storm (documented as 34<W<64; the file assigns 0 at exactly 34 kt as well); 1 category 1 (64<=W<83); 2 category 2 (83<=W<96); 3 category 3 (96<=W<113); 4 category 4 (113<=W<137); 5 category 5 (W>=137)."),
    "USA_POCI": ("double", "Pressure of the last closed isobar, mb, 900 to 1050. Not best-tracked (not reanalysed)."),
    "USA_ROCI": ("double", "Radius of the last closed isobar, nmile, 0 to 999. Not best-tracked (not reanalysed)."),
    "USA_RMW": ("double", "Radius of maximum winds, nmile, 0 to 999. Only best-tracked for NHC in 2021 and later and for some historical Atlantic storms near US landfall; not best-tracked elsewhere."),
    "USA_EYE": ("double", "Eye diameter, nmile, 0 to 120. Not best-tracked (not reanalysed)."),
    "TOKYO_GRADE": ("int32", "JMA grade: 1 not used; 2 tropical depression (TD); 3 tropical storm (TS); 4 severe tropical storm (STS); 5 typhoon (TY); 6 extratropical cyclone (L); 7 just entering the JMA area of responsibility; 8 not used; 9 tropical cyclone of TS intensity or higher."),
    "TOKYO_R50_DIR": ("int32", "Direction of the longest 50 kt wind radius. " + DIRECTION_CODES),
    "TOKYO_R50_LONG": ("double", "The longest radius of 50 kt winds or greater, nmile (JMA)."),
    "TOKYO_R50_SHORT": ("double", "The shortest radius of 50 kt winds or greater, nmile (JMA)."),
    "TOKYO_R30_DIR": ("int32", "Direction of the longest 30 kt wind radius. " + DIRECTION_CODES),
    "TOKYO_R30_LONG": ("double", "The longest radius of 30 kt winds or greater, nmile (JMA)."),
    "TOKYO_R30_SHORT": ("double", "The shortest radius of 30 kt winds or greater, nmile (JMA)."),
    "TOKYO_LAND": ("int32", "JMA indicator of landfall or passage: landfall or passage over the Japanese islands occurred within one hour after the time of the analysis with this indicator."),
    "CMA_CAT": ("int32", "Intensity category under the Chinese National Standard for Grade of Tropical Cyclones (used since 15 June 2006): 0 weaker than tropical depression or unknown; 1 tropical depression (10.8-17.1 m/s); 2 tropical storm (17.2-24.4 m/s); 3 severe tropical storm (24.5-32.6 m/s); 4 typhoon (32.7-41.4 m/s); 5 severe typhoon (41.5-50.9 m/s); 6 super typhoon (>=51.0 m/s); 9 extratropical cyclone stage."),
    "CMA_WIND": ("double", "Two-minute mean maximum sustained wind near the centre, converted to knots from m/s. A value of 17 knots (originally 9 m/s) means the wind was under 10 m/s."),
    "CMA_PRES": ("double", "Minimum pressure near the centre, hPa (mb)."),
    "HKO_CAT": ("string", "HKO storm type (seven types since 2009): LW low (<22 kt), TD tropical depression (22-33 kt), TS tropical storm (34-47 kt), STS severe tropical storm (48-63 kt), T typhoon (64-80 kt), ST severe typhoon (81-99 kt), SuperT super typhoon (>=100 kt). IBTrACS applied these categories to all HKO data."),
    "KMA_CAT": ("string", "KMA category: TD tropical depression (>14 m/s), TS tropical storm (17-25 m/s), STS severe tropical storm (25-33 m/s), TY typhoon (33 m/s or higher), L extratropical cyclone."),
    "KMA_WIND": ("double", "Maximum sustained wind speed around the centre, converted to knots from m/s (10-minute mean)."),
    "KMA_PRES": ("double", "Central pressure, hPa, at 2 hPa intervals at or above 990 hPa and 5 hPa below."),
    "KMA_R50_DIR": ("double", "Direction of the shortest 25 m/s wind radius, degrees (as the column documentation states)."),
    "KMA_R50_LONG": ("double", "The longest radius of 25 m/s winds or greater, nmile."),
    "KMA_R50_SHORT": ("double", "The shortest radius of 25 m/s winds or greater, nmile."),
    "KMA_R30_DIR": ("double", "Direction of the shortest 15 m/s wind radius, degrees (as the column documentation states)."),
    "KMA_R30_LONG": ("double", "The longest radius of 15 m/s winds or greater, nmile."),
    "KMA_R30_SHORT": ("double", "The shortest radius of 15 m/s winds or greater, nmile."),
    "NEWDELHI_GRADE": ("string", "IMD type of disturbance: low pressure area (W<17 kt); D depression (17<=W<28); DD deep depression (28<=W<34); CS cyclonic storm (34<=W<48); SCS severe cyclonic storm (48<=W<64); VSCS very severe cyclonic storm (64<=W<120); super cyclonic storm (W>=120 kt; the column documentation abbreviates it SCS too). The file also holds ESCS, SCS(H), SuCS and SUCS, which the column documentation does not define (IMD's current scale names an extremely severe cyclonic storm ESCS and a super cyclonic storm SuCS), and grades do not always match the wind ranges above."),
    "NEWDELHI_CI": ("double", "IMD Dvorak current intensity (CI) number. The column documentation gives no further description."),
    "NEWDELHI_DP": ("double", "IMD pressure value, mb. The column documentation gives no description beyond the unit."),
    "NEWDELHI_POCI": ("double", "IMD pressure of the outermost closed isobar, mb."),
    "REUNION_TYPE": ("int32", "La Reunion system type: 1 tropics, disturbance (no closed isobars); 2 <34 kt (<17 m/s) winds and at least one closed isobar; 3 34-63 kt (17-32 m/s); 4 >63 kt (>32 m/s); 5 extratropical; 6 dissipating; 7 subtropical cyclone; 8 overland; 9 unknown."),
    "REUNION_TNUM": ("double", "Dvorak T-number (La Reunion)."),
    "REUNION_CI": ("double", "Dvorak CI-number (La Reunion)."),
    "REUNION_RMW": ("double", "Radius of maximum winds, nmile (La Reunion)."),
    "REUNION_GUST": ("double", "Maximum wind gust, knots (La Reunion)."),
    "REUNION_GUST_PER": ("double", "Gust period, seconds (La Reunion)."),
    "BOM_TYPE": ("int32", "BoM ADAM type code at the time of the observation: NULL unknown; 10 tropics, disturbance (no closed isobars); 20 <34 kt (17 m/s) winds and at least one closed isobar; 21 34-63 kt in two or fewer quadrants; 30 34-63 kt in more than two quadrants; 40 >63 kt (>32 m/s); 50 extratropical (no gales); 51 extratropical (with gales); 52 extratropical (max wind unknown); 60 dissipating (no gales); 70 subtropical cyclone (no gales); 71 subtropical cyclone (with gales); 72 subtropical cyclone (max wind unknown); 80 overland (no gales); 81 overland (gales); 91 tropical cold-cored monsoon low (gales away from centre)."),
    "BOM_WIND": ("double", "Estimated maximum mean wind around the cyclone, in the vicinity of the centre, knots (10-minute mean)."),
    "BOM_PRES": ("double", "Central pressure of the cyclone, mb."),
    "BOM_TNUM": ("double", "Dvorak T-number (BoM). The column documentation gives no further description."),
    "BOM_CI": ("double", "Dvorak CI-number (BoM). The column documentation gives no further description."),
    "BOM_RMW": ("double", "Mean radius from the system centre of the maximum mean wind, nmile."),
    "BOM_ROCI": ("double", "Estimated mean radius of the outermost closed isobar (1 hPa spacing), nmile."),
    "BOM_POCI": ("double", "Environmental pressure in which the cyclone is embedded, mb."),
    "BOM_EYE": ("double", "Mean radius of the cyclone eye, nmile."),
    "BOM_POS_METHOD": ("int32", "BoM ADAM code for how the centre position was derived: NULL unknown; 1 no sat, no rad, no obs; 2 no sat, no rad, obs only; 3 sat IR/Vis, no clear eye; 4 sat IR/Vis, clearly defined eye; 5 aircraft radar report; 6 land-based radar report; 7 sat IR/Vis and rad and obs; 8 report inside eye; 10 sat scatterometer; 11 sat microwave; 12 manned aircraft reconnaissance; 13 UAV aircraft reconnaissance."),
    "BOM_PRES_METHOD": ("int32", "BoM ADAM code for how central pressure was derived: NULL unknown or N/A; 1 aircraft or dropsonde observation; 2 over-water observation (for example buoy); 3 over-land observation; 4 instrument, unknown type; 5 derived directly from Dvorak; 6 derived from wind via a P-W equation; 7 estimate from surrounding obs; 8 extrapolation from radar; 9 other."),
    "BOM_GUST": ("double", "Estimated maximum wind gust around the cyclone, in the vicinity of the centre, open-terrain estimate, knots."),
    "BOM_GUST_PER": ("double", "Period of the gust, seconds. Only used when data arrive in WMO format not based on 3-second gusts; all Australian data should be 3-second gusts."),
    "NADI_CAT": ("int32", "Nadi assigned category. The column documentation lists no code values."),
    "DS824_STAGE": ("string", "ds824 stage: TC tropical cyclone."),
    "TD9636_STAGE": ("int32", "TD9636 stage, an estimate of the highest winds at the time (for some early years the whole storm was coded with its highest stage): 0 tropical disturbance (1969 onward); 1 depression <34 kt; 2 storm 34-63 kt; 3 point where wind reached 64 kt (43-47 kt in the N Indian); 4 hurricane >64 kt (>48 kt in the N Indian); 5 extratropical; 6 dissipating; 7 unknown intensity or doubtful track."),
    "TD9636_WIND": ("double", "Estimated highest wind speed at the time indicated, knots (1-minute). These estimates are subjective and must be interpreted with caution."),
    "TD9635_ROCI": ("double", "Size (radius of system), nmile (TD9635)."),
    "NEUMANN_CLASS": ("string", "Neumann class: EX extratropical, TC tropical, MM missing."),
    "MLC_CLASS": ("string", "Chenoweth storm classification: EX extratropical, HU hurricane, LO low, MH major hurricane, SD subtropical depression, SS subtropical storm, TD tropical depression, TS tropical storm, TW (undefined in the column documentation), WV open wave."),
    "USA_GUST": ("double", "Gust reported by the USA_AGENCY, knots."),
    "USA_SEAHGT": ("double", "Wave height for the radii given in USA_SEARAD_*, ft."),
    "STORM_SPEED": ("double", "Translation speed of the system, calculated from the LAT and LON positions, knots."),
    "STORM_DIR": ("double", "Translation direction of the system, calculated from LAT and LON: the direction it is moving toward, degrees east of north (0-360), rounded to 5 degree intervals."),
}

# The CSV header, in order. The build compares it with the file.
COLUMNS = (
    "SID SEASON NUMBER BASIN SUBBASIN NAME ISO_TIME NATURE LAT LON WMO_WIND WMO_PRES WMO_AGENCY "
    "TRACK_TYPE DIST2LAND LANDFALL IFLAG USA_AGENCY USA_ATCF_ID USA_LAT USA_LON USA_RECORD USA_STATUS "
    "USA_WIND USA_PRES USA_SSHS USA_R34_NE USA_R34_SE USA_R34_SW USA_R34_NW USA_R50_NE USA_R50_SE "
    "USA_R50_SW USA_R50_NW USA_R64_NE USA_R64_SE USA_R64_SW USA_R64_NW USA_POCI USA_ROCI USA_RMW USA_EYE "
    "TOKYO_LAT TOKYO_LON TOKYO_GRADE TOKYO_WIND TOKYO_PRES TOKYO_R50_DIR TOKYO_R50_LONG TOKYO_R50_SHORT "
    "TOKYO_R30_DIR TOKYO_R30_LONG TOKYO_R30_SHORT TOKYO_LAND CMA_LAT CMA_LON CMA_CAT CMA_WIND CMA_PRES "
    "HKO_LAT HKO_LON HKO_CAT HKO_WIND HKO_PRES KMA_LAT KMA_LON KMA_CAT KMA_WIND KMA_PRES KMA_R50_DIR "
    "KMA_R50_LONG KMA_R50_SHORT KMA_R30_DIR KMA_R30_LONG KMA_R30_SHORT NEWDELHI_LAT NEWDELHI_LON "
    "NEWDELHI_GRADE NEWDELHI_WIND NEWDELHI_PRES NEWDELHI_CI NEWDELHI_DP NEWDELHI_POCI REUNION_LAT "
    "REUNION_LON REUNION_TYPE REUNION_WIND REUNION_PRES REUNION_TNUM REUNION_CI REUNION_RMW "
    "REUNION_R34_NE REUNION_R34_SE REUNION_R34_SW REUNION_R34_NW REUNION_R50_NE REUNION_R50_SE "
    "REUNION_R50_SW REUNION_R50_NW REUNION_R64_NE REUNION_R64_SE REUNION_R64_SW REUNION_R64_NW BOM_LAT "
    "BOM_LON BOM_TYPE BOM_WIND BOM_PRES BOM_TNUM BOM_CI BOM_RMW BOM_R34_NE BOM_R34_SE BOM_R34_SW "
    "BOM_R34_NW BOM_R50_NE BOM_R50_SE BOM_R50_SW BOM_R50_NW BOM_R64_NE BOM_R64_SE BOM_R64_SW BOM_R64_NW "
    "BOM_ROCI BOM_POCI BOM_EYE BOM_POS_METHOD BOM_PRES_METHOD NADI_LAT NADI_LON NADI_CAT NADI_WIND "
    "NADI_PRES WELLINGTON_LAT WELLINGTON_LON WELLINGTON_WIND WELLINGTON_PRES DS824_LAT DS824_LON "
    "DS824_STAGE DS824_WIND DS824_PRES TD9636_LAT TD9636_LON TD9636_STAGE TD9636_WIND TD9636_PRES "
    "TD9635_LAT TD9635_LON TD9635_WIND TD9635_PRES TD9635_ROCI NEUMANN_LAT NEUMANN_LON NEUMANN_CLASS "
    "NEUMANN_WIND NEUMANN_PRES MLC_LAT MLC_LON MLC_CLASS MLC_WIND MLC_PRES USA_GUST BOM_GUST "
    "BOM_GUST_PER REUNION_GUST REUNION_GUST_PER USA_SEAHGT USA_SEARAD_NE USA_SEARAD_SE USA_SEARAD_SW "
    "USA_SEARAD_NW STORM_SPEED STORM_DIR"
).split()


def _family(name: str) -> tuple[str, str] | None:
    """Type and description for the per-agency columns that share a pattern."""
    prefix, _, rest = name.partition("_")
    if prefix not in AGENCIES:
        return None
    who, wind_period = AGENCIES[prefix]
    if rest == "LAT":
        return "double", f"Latitude reported by {who}, degrees north."
    if rest == "LON":
        return "double", f"Longitude reported by {who}, degrees east."
    if rest == "WIND":
        return "double", f"Maximum sustained wind speed reported by {who}, knots ({wind_period}). Not directly comparable with other agencies' winds."
    if rest == "PRES":
        return "double", f"Central pressure reported by {who}, mb."
    for size in ("34", "50", "64"):
        for quad, word in QUADRANT.items():
            if rest == f"R{size}_{quad}":
                return "double", f"{size} kt wind radii maximum extent in the {word} quadrant, nmile, from {who}."
    for quad, word in QUADRANT.items():
        if rest == f"SEARAD_{quad}":
            return "double", f"Radial extent of seas (as defined in USA_SEAHGT) from the storm centre to the {word.removesuffix('ern')}, nmile."
    return None


def column(name: str) -> tuple[str, str]:
    """(type, description) for one CSV column."""
    if name in SPECIFIC:
        return SPECIFIC[name]
    found = _family(name)
    if found is None:
        raise KeyError(f"no schema entry for IBTrACS column {name}")
    return found


# Columns of the per-storm line table, derived by tools/ibtracs.py. Each
# description says how the value is computed from the track points.
LINE_COLUMNS: list[tuple[str, str, str]] = [
    ("SID", "string", "Storm identifier, as in the track points. Join key to track-points."),
    ("SEASON", "int32", "Season of the storm, as in the track points (Southern Hemisphere storms after 1 July count in the next year)."),
    ("NUMBER", "int32", "Cardinal number of the system for that season, as in the track points."),
    ("NAME", "string", "Storm name as in the track points; UNNAMED when no agency gave one."),
    ("BASIN", "string", "Basin of the first point of the track (genesis basin). Codes as in the track points."),
    ("SUBBASIN", "string", "Sub-basin of the first point of the track. Codes as in the track points."),
    ("BASINS", "string", "Every basin the track entered, comma-separated in order of first entry."),
    ("TRACK_TYPE", "string", "TRACK_TYPE of the storm's points (one value per storm in this release; the build fails if a storm mixes types). Spur tracks should usually be left out of storm counts."),
    ("PROVISIONAL", "boolean", "True when TRACK_TYPE is PROVISIONAL, PROVISIONAL_spur, US-PROVISIONAL or US-PROVISIONAL_spur: real-time data that NCEI replaces after reanalysis."),
    ("USA_ATCF_ID", "string", "First non-null USA_ATCF_ID of the storm's points."),
    ("START_TIME", "timestamp", "Earliest ISO_TIME of the storm's points, UTC."),
    ("END_TIME", "timestamp", "Latest ISO_TIME of the storm's points, UTC."),
    ("POINT_COUNT", "int32", "Number of track points (rows in track-points) for the storm."),
    ("WMO_WIND_MAX", "double", "Maximum WMO_WIND over the storm's points, knots. Mixes averaging periods between agencies; see WMO_WIND."),
    ("WMO_PRES_MIN", "double", "Minimum WMO_PRES over the storm's points, mb."),
    ("USA_WIND_MAX", "double", "Maximum USA_WIND over the storm's points, knots (1-minute mean). The most consistent global wind column, but absent for many storms before the satellite era."),
    ("USA_PRES_MIN", "double", "Minimum USA_PRES over the storm's points, mb."),
    ("USA_SSHS_MAX", "int32", "Maximum USA_SSHS over the storm's points (-5 to 5); 1 to 5 are Saffir-Simpson categories. Codes as in the track points."),
    ("LANDFALL", "boolean", "True when any point has LANDFALL = 0 (landfall within 3 hours of that point)."),
    ("DIST2LAND_MIN", "double", "Minimum DIST2LAND over the storm's points, km."),
]
