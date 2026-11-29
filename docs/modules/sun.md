# Sun geometry

Code: `src/visionhousing/context/sun_geometry.py`. Settings: `assumptions/context/sun.yaml`. Command: `visionhousing context-sun-geometry --state ST`. Tests: `tests/test_sun_geometry.py`.

Part of the state context layer: background facts shown beside the estimate, never used in it. Nothing here is a ledger entry, and no model module imports it.

## What it does

It answers a simple question from the sun's position alone: on four days of the year, how high does the noon sun get where a state's residents live, and how long is the shadow of a backyard home or a three-storey building?

For each state it writes one file, `data/context/<ST>/sun_geometry.json`, with these values for three latitudes ("south", "middle", "north") and four days (21 December, 20 March, 21 June, 22 September):

| Value | Formula |
|---|---|
| Noon sun altitude | asin(sin φ sin δ + cos φ cos δ), plus refraction |
| Shadow per metre of height at noon | 1 / tan(altitude) |
| Noon shadow of each prototype building | height / tan(altitude) |
| Hours of sun between 9:00 and 15:00 solar time above a minimum altitude | count of one-minute steps with altitude at or above the threshold, times one minute |
| Hours of that sun lost at a point 3, 6, 10 and 15 m north of each building | steps where tan(altitude) < height × cos(bearing from due south) / distance |

Every value is a record: its id, value, unit, the formula with the numbers filled in, its inputs, the settings it used and its sources. The file says "Context — not used in the estimate" and `feeds_model: false`.

## Terms

- **Altitude**: degrees of the sun above the horizon. **Azimuth** (bearing): compass direction of the sun, clockwise from north; 180° is due south.
- **Declination (δ)**: how far north or south of the equator the sun stands that day, between about −23.4° and +23.4°.
- **Equation of time**: how far true solar time runs ahead of clock time, up to about 16 minutes.
- **True solar time**: 12:00 is the moment the sun crosses due south. Every time in the table is solar time, so no time zones or daylight saving enter.
- **Refraction**: the air bends sunlight, so the sun looks slightly higher than it is; about half a degree at the horizon, almost nothing high up.

## Method

**Sun position.** The module follows the equations NOAA publishes for its solar calculator, which are the low-accuracy method in Meeus, *Astronomical Algorithms*, chapter 25: mean longitude and anomaly of the sun, the equation of centre, the apparent longitude, the obliquity of the ecliptic, then the declination and the equation of time. Altitude and azimuth follow from the latitude, the declination and the hour angle (15° per hour from solar noon). NOAA's standard refraction formula is added. The code was written here from the published equations; no outside code is used.

**Where in the state.** The latitudes are not typed in. They come from the state pack's 2020 census blocks: each block's residents are its housing units times its tract's residents per housing unit (survey estimates), and the module takes the residents-weighted 10th, 50th and 90th percentiles of block latitude. The middle 80% of residents live between "south" and "north". The longitude is the residents-weighted median; it only sets the moment in universal time, which moves the declination by a few thousandths of a degree.

**Shade from a building.** The building is treated as a long east-west wall of its height on flat ground, with the point due north of it. Light from a sun at bearing γ from due south reaches the point over the wall only if tan(altitude) ≥ height × cos γ / distance. This is the most shade the building could cast on that point; a short building casts less in the morning and afternoon. At the equinoxes the sun's angle seen across such a wall stays at 90° minus the latitude all day, so a point is either shaded for the whole window or not at all.

## Settings (`assumptions/context/sun.yaml`)

Year and the four days; the latitude quantiles; the prototype heights (one-storey ADU, two-storey ADU, three-storey missing-middle building) with a reason for each; the solar-time window; the minimum altitudes; the step length; the distances north. Changing a setting and rerunning the command rewrites the file. This folder is left out of every run fingerprint, so a change never moves an estimate or a cache key.

## How it is tested

- Against published worked examples: Meeus Example 25.a (apparent longitude, obliquity, right ascension and declination of the sun on 1992 October 13, within 0.0002°) and Example 28.b (equation of time); the worked example in NREL's Solar Position Algorithm report (zenith and azimuth within 0.02°, declination within 0.01°, equation of time within 0.02 minutes).
- Identities: noon altitude without refraction = 90° − latitude + declination, with the sun due south; morning mirrors afternoon on a solstice; declination ±23.44° at the solstices.
- Shadow length = height / tan(altitude); infinite with the sun at or below the horizon.
- Hours of sun and hours lost checked by hand on one-minute steps.
- The Testland table: record count, each building's shadow = height × shadow per metre, written file equals the built table, and the command line.

## Limits

Flat ground; clear sky; no trees and no other buildings; a long wall is the most shade a building could cast; four days only; three latitudes stand for a whole state. A real yard gets less sun than this table says.

## Where it is shown (views)

The Place screen's "Sun and shade" tab (`web/js/ui/context-card.js`, texts from `src/visionhousing/context/panel.py`, words in `assumptions/context/panel.yaml`):

- **Homes with a sunny yard, by season.** Four rows in season order (21 December, 20 March, 21 June, 22 September), each with its test, middle value and range, for the state or the picked county. Under them: how the shares were made and from how many sampled tiles (from `sun_yard.json`), the yardstick sentence, and the limits, largest first. A state without sunny-yard records prints "Not in this build".
- **Sun height and shadow length on four days.** The middle latitude's noon sun height and each prototype's noon shadow, then the hours of sun lost 3, 6, 10 and 15 m north of each prototype (sun at least 3° up, a setting in `panel.yaml`), each with the range from the southern to the northern latitude. This trimmed table is inside the state's `context.json` on the static site (under 1,500 bytes gzipped); every record with its formula is at `GET /api/v1/states/{st}/context/sun-geometry?full=true` in the local app.

The State, Reform and Compare screens show no sun value.

# Sunny yards (sampled)

Code: `src/visionhousing/context/sun_yard.py` (shadows, yards, sample, scale-up), `src/visionhousing/context/sun_sources.py` (readers), `src/visionhousing/context/indicators/sun.py` (context records). Settings: `assumptions/context/sun.yaml`, section `yard`. Commands: `visionhousing context-sun-yard plan|sample|aggregate --state ST`, then `visionhousing context build --state ST` (and `--state US` for state rows). Tests: `tests/test_sun_yard.py`.

Context only: no model module imports it and its settings are outside every run fingerprint.

## The question

Of a state's single-family lots, what share has a **sunny yard**: at least half of the yard (the lot's open ground, measured at ground level) gets at least two hours of direct sun on the day? This is the garden test in BRE BR 209, *Site layout planning for daylight and sunlight* (2022), which uses 21 March. It is shown for four days:

| Record | Day | Hours needed | Trees |
|---|---|---|---|
| `sun_yard_mar20` | 20 March | 2 | bare (leaves off) |
| `sun_yard_sep22` | 22 September | 2 | in leaf |
| `sun_yard_dec21` | 21 December | 2 | bare |
| `sun_yard_jun21` | 21 June | 6 ("full sun" for lawns and planting) | in leaf |

The sun is almost the same on the two equinoxes. The trees are not, so the two equinox records differ mostly through the trees.

## Method

1. **Tiles.** A tile is a 400 m square core with a 150 m margin, on a grid of 1 ground metre in Web Mercator (north stays straight up; the scale factor at the tile centre turns map metres into ground metres).
2. **Layers** (all read by script per tile, held in memory, never saved): bare ground from USGS 3DEP at 1 m; building outlines, use and height from USA Structures; missing heights from Microsoft's model heights, Massachusetts parcel storeys (storeys × 3 m + 1.5 m), or a typical height; tree heights from the Meta and WRI canopy height maps v2 (cells under 2 m are not trees; cells under a building are not trees); lot lines from MassGIS parcels (Massachusetts) and Philadelphia Water Department parcels (Philadelphia).
3. **Shadows.** For every 30-minute step with the sun at least 3° up, a sheared running-maximum sweep marks each cell in shadow or in sun. A cell is in shadow when, along the grid line toward the sun, some cell's `height + distance × tan(altitude)` is above the cell's own ground. The sweep gives exactly the answer of a slow cell-by-cell walk along the same lines (tested in all directions).
4. **Readings.** *Central*: buildings at their central height; a crown passes a set share of the sun (0.5 with leaves off, 0.1 in leaf). *Low*: buildings at the top of their height range, solid crowns, and sun lower than atan(20 m / 150 m) counted as blocked beyond the margin. *High*: buildings at the bottom of their range, no trees. Height ranges depend on where the height came from (settings).
5. **Yards.** With lot lines: the lot's open cells. A lot is single-family by its use code (Massachusetts 101x) or when most of its building area is a USA Structures "Single Family Dwelling" (Philadelphia). Without lot lines: the open ground within 15 m of a single-family building and nearer to it than to any other building. A lot is *attached* when its building touches a building on another lot. A yard needs at least 9 m² to be measured. Only counts leave a tile.
6. **Sample.** Tiles are drawn with a fixed seed in proportion to single-family homes (block housing units × the tract's single-family share), within strata of area type (urban, suburban, rural, from the state pack) × the tract's main single-family type. Tiles do not overlap; asking for more tiles keeps the earlier ones (a test checks that the first tiles of every stratum stay the same when the plan grows). The planned number per stratum is a setting by state (`tiles_per_stratum`). New tiles are measured thinnest stratum first: round by round, each stratum's next tile in the seeded order, the strata with the fewest measured tiles first.
7. **1 m ground.** Before a tile is measured, the elevation service is asked once more, on a coarse check grid, for 1 m lidar projects only (setting `fine_ground`). A tile where too little of its area has 1 m ground is saved as a failed record and never measured on coarser ground, never counted as zero and never tried again. Fetches that fail on every retry are logged and tried again on the next run. `sun_yard.json` lists, per stratum, the tiles planned, measured, failed for want of 1 m ground, failed on fetching and not yet tried.
8. **Shares.** For each area type and building type (detached, attached), the share is the mean of tile shares in each stratum, combined by the strata's homes of that type. The range is the 5th percentile of a tile bootstrap of the low reading to the 95th percentile of the high reading. Where yards were estimated, each tile's share is corrected by the gap between the estimate and real lots, measured in the tiles of both pilot states that have real lot lines: the central value moves by the mean gap, the low and high values by its 90th and 10th percentiles. The gap is taken by area type when at least five tiles measured it, else pooled. States without open lot lines in the sample (Vermont, Wyoming) have no real-lot tiles of their own, so their correction is borrowed from Pennsylvania and Massachusetts: `sun_yard.json` says so in words (`yard_estimate_correction`), and every record of such a state carries the label `assumed`.
9. **Too thin to report.** A share is reported from its own tiles only when enough tiles have enough lots of that kind (setting `min_tiles_to_report`). Otherwise the other building type's share in the same area type is used and the cell says so; if that one is thin too, its homes are left out, and a place's `coverage` shows the share of its homes that have a value. A record is marked `thin` when at least `thin_row_share` of its homes get a borrowed share. A place where fewer than `min_coverage_to_report` of its single-family homes have a share gets no value (`missing`, with its coverage): rural Vermont tiles, for example, seldom hold five estimated yards, so rural Vermont is too thin to report and so is the Vermont state row.
10. **Scale-up (modelled).** A tract's share = (detached homes × the detached share for its area type + attached homes × the attached share) ÷ single-family homes, from the survey counts in the state pack. Counties and the state add tracts up by single-family homes. Values, ranges, the sample size by stratum, the validation and the limits are written to `data/context/<ST>/sun_yard.json`; `indicators/sun.py` turns them into `basis: modeled` records with low and high values.

## Validation

In Philadelphia the City publishes measured building heights (Licenses and Inspections footprints). Validation tiles there are measured three times: with the heights the sample uses, with the measured heights, and with model heights only. The file reports the height differences (USA Structures and Microsoft against measured) and, per day, the sunny share under each set of heights and how often each lot gets the same answer.

## The canopy reader

`sun_sources.read_tiff_header` and `read_tiff_window` read only the parts of a large tiled TIFF that a window needs, by HTTP range requests: the directory, then the 512-pixel blocks the window touches (about 250 KB a tile). Classic TIFF, one band, tiles or strips, no compression or Deflate, no predictor; anything else stops with an error. Tested on synthetic files written by the project's own GeoTIFF writer.

## Limits (largest first)

Trees: tree heights are an imagery model and the share of sun a crown passes is a setting; the range runs from no trees to solid crowns. Building heights: measured in few places. Lot lines: real only in Massachusetts and Philadelphia; elsewhere the yard is estimated and the estimate can include streets and shared ground; in Vermont and Wyoming the correction for that is borrowed and untested there. Tiles without 1 m ground are left out, so places without lidar are under-sampled. Where USA Structures joins a row of houses into one outline, an estimated yard counts the row once. Clear sky only. Four days. Hills beyond the 150 m margin are not seen. Every tract value is modelled from the sample.
