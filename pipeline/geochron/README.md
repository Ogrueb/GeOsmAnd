# Measured ages add-on (USGS Geochron)

Radiometric and other measured ages as points, in a separate file `<Name>_ages_2.obf`
beside the geology map, so a unit can be checked against where its age actually comes
from. `build.py` builds it unless `--no-ages`; on its own:

    python3 geochron/build_geochron.py colorado --geochron ~/Downloads/geochron_v4/

The geology style draws it (Configure map > Map rendering > Hide > **Hide dated samples**
turns it off).

## Source

USGS Geochron: A database of geochronological and thermochronological dates and data
(Hillenbrand and others, ver. 4.0, May 2025), USGS data release
[doi:10.5066/P9RZNPIF](https://doi.org/10.5066/P9RZNPIF), public domain. It is on
ScienceBase, which answers scripts with a browser check, so download it in a browser:
`samples_USGS_data_release_v4.csv`, the per-method `<method>_USGS_data_release_v4.csv` files
and `Data Dictionary_v4.csv` (about 380 MB for the whole country). Pass the folder or a zip
of it with `--geochron`, or put the files in `raw/geochron/`.

## From rows to points

| Step | Rule | Colorado (Nov 2026) |
|---|---|---|
| Samples in the box and outline | `lat`, `long` of the samples file | 2,198 (21 more fall just outside the state) |
| Analyses dropped | rows whose `parent<method>id` points at a summary row (heating steps, zircon spots, single grains) | 19,391 U-Pb rows stand for 464 samples |
| Ages kept | summary rows whose `ageintpnclass` says what the age means; "no interpretation", "none", "single step" and "detrital age" are left out | 2,179 ages on 1,902 samples (296 samples have none) |
| Best age per meaning | one age per meaning, material and method: plateau, isochron, weighted mean or concordia before total fusion or a single analysis | |
| Points | samples at the same spot (to about 1 m) share one point | 1,542 points; the largest holds 26 samples |
| Rock unit | the sample's `geologicalunit`; if blank, the geology polygon beneath (from the build's `units.gpkg`, or Macrostrat's map when run on its own), marked "from the geologic map" | |

Units: Geochron stores most ages in Ma, and radiocarbon, luminescence, cosmogenic and
U-series ages in ka. Radiocarbon uses the calibrated age when there is one and says
"radiocarbon years, uncalibrated" otherwise. Whether an uncertainty is 1σ or 2σ is read
from the data dictionary for each method and printed on the card.

## On the map

A clock on a coloured dot from zoom 12 and the age as a label from zoom 13 ("1.71 Ga",
"66.0 Ma", "≤1.72 Ga" for a maximum depositional age). The colour is the kind of the lead
age at that point:

| Colour | `geochron:kind` | Interpretation classes |
|---|---|---|
| red | `formation` | crystallization, emplacement, eruption (and their minimum and maximum) |
| purple | `metamorphic` | metamorphic |
| teal | `cooling` | cooling (argon on micas, fission track, (U-Th)/He) |
| orange | `depositional` | maximum depositional, depositional, sedimentation |
| grey | `other` | not specified, minimum age, inherited, Pb loss, mineralization, alteration, radiocarbon "organism age", exposure ages |

Each point is also a stock `geological=outcrop` POI, so a tap opens its card (OsmAnd opens
cards for POIs, not plain map points); the style hides the stock outcrop icon on them.

## The card

Title: the lead age, method and material, such as "66.0 Ma Ar/Ar whole rock". The rows use
keys OsmAnd's card shows: `description`, `ref` (the authors' sample IDs) and `website`
(the publication's DOI or URL). One sample reads:

> Age: 66.0 ± 0.2 Ma (1σ), eruption age
> Method: 40Ar/39Ar on whole rock (isochron)
> Rock: Shoshonite, Flow 3, Table Mountain Shoshonite
> Source: Millikin, A.E.G., Morgan, L.E., and Noblett, J., 2018, 40Ar/39Ar geochronology and petrogenesis of the Table Mountain Shoshonite, Golden, Colorado, U.S.A.: Rocky Mountain Geology, v. 53, no. 1, p. 1-28 doi.org/10.24872/rmgjournal.53.1.1
> Record: USGS Geochron sample NTM02; coordinates as published

Further ages of the same sample (other minerals or meanings) follow as "Also:" rows.
A point with several samples lists one line per age, with the sample and a short
reference; samples that share one age (an isochron through several samples) share a line,
and the list stops at 8 lines (`--max-lines`).

## Files

| File | What |
|---|---|
| `build_geochron.py` | runs the steps; `--geochron`, `--units`, `--no-unit-lookup`, `--outline`, `--out`, `--no-obf` |
| `prepare_geochron.py` | CSV files -> `ages.gpkg` and `ages_report.json` |
| `geochron_translation.py` | ogr2osm tags |
| `osmand/geochron_rendering_types.xml` | the OBF tag types, appended to the shared file for this build only |
| `../scripts/07d_verify_ages.sh` | counts points in the OBF map section and POI index against the report |
