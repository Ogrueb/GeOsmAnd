# Geology maps for OsmAnd, built from Macrostrat

Turns Macrostrat's harmonised geologic maps into an OsmAnd map file (OBF)
for any US state or bounding box. Rock units show as tappable areas whose
Details give age, lithology and the published description. Faults, fold
axes and dikes are drawn as lines. Everything works offline once the file
is on the phone.

Prebuilt files are published where convenient (for example Colorado,
74.7 MB). For any other region, or for newer data, build it yourself with
one command.

## Quick start

### With Docker (Windows, macOS, Linux)

Install Docker Desktop (or Docker Engine), then from this folder:

```
docker build -t geology-obf .
docker run --rm -v "$PWD/geology-data:/data" geology-obf colorado
```

On Windows PowerShell, use `-v "${PWD}\geology-data:/data"`. The map ends up in
`geology-data/out/colorado_geology/`.

### Without Docker (Debian, Ubuntu, or Windows WSL)

```
./install.sh                 # system packages (sudo), Python packages, OsmAndMapCreator
geology-build colorado
```

### Put it on the phone

Copy `Colorado_geology_2.obf`, optionally `Colorado_mines_2.obf`, and
`geology.render.xml` from the output folder to the phone and open each with OsmAnd, or put them in
OsmAnd's app folder: `Android/data/net.osmand/files/` for OsmAnd from Google Play,
`Android/data/net.osmand.plus/files/` for OsmAnd~ from F-Droid. Then pick the **Geology** map style
under Configure map > Map style. The style's options (colours by class or
Macrostrat colours, fill strength, markers) are under Configure map.

**Rename the style when it changes** (for example `geology_v12.render.xml`).
OsmAnd lists a style by its file name, and importing a file with the same
name as the one already on the phone does not reliably replace it, so the
phone can keep drawing an old copy. Alternatively delete the old file first.

Tap a coloured area at zoom 13 or closer to see the description.

## Choosing a region

```
geology-build --list                          # names of all regions
geology-build new_mexico                      # any US state, by name
geology-build boulder                         # Boulder County, CO
geology-build --bbox -106.5 38.5 -105.5 39.5 --name sawatch
```

Region boxes come from US Census state outlines (via the us-atlas package),
padded by 0.01°. A state's box also takes in slivers of its neighbours, so
since 26 Nov 2026 a state build is **clipped to the state's own border**:
units, faults, fault markers, mines and strike-and-dip measurements outside
it are left out (see "Clipping to the state border" below). `boulder` and
`--bbox` builds keep their whole box.

| Option | What it does |
|---|---|
| `--bbox W S E N` | any box in degrees, instead of a named region |
| `--name NAME` | output name (default `<region>_geology`) |
| `--no-lines` | leave out faults, folds and dikes (skips about 5,000 tile requests for a state) |
| `--lines-zoom 13` | fetch lines from z13 tiles: a few % more short lines for 4x the requests |
| `--points` | add a point per unit, indexed as an outcrop POI, so stock OsmAnd shows an icon and Search finds units by name (Colorado: about +45 MB) |
| `--prefer ID ...` | Macrostrat source_ids to rank first where maps overlap |
| `--outline FILE` | clip every layer to this polygon (GeoJSON) instead of the state's border |
| `--no-clip` | keep the whole box, neighbouring slivers included (the rule before 26 Nov 2026) |
| `--pause S` | seconds between requests (default 0.5 for the API, 0.25 per tile worker) |
| `--keep-work` | keep the intermediate files (about 1 GB for a state) |
| `--data DIR` | where `raw/`, `work/` and `out/` go (default: current folder; `/data` in Docker) |
| `--check` | test that Macrostrat's API still behaves as the fetch expects (8 requests), then exit |

## What you get

`out/<name>/` holds:

* `<Name>_2.obf`: the map.
* `<Name>_mines_2.obf`: the mines add-on (see "Extra layers").
* `<Name>_strike_dip_2.obf`: the strike-and-dip add-on (see "Extra layers").
* `<Name>_ages_2.obf`: the measured-ages add-on (see "Extra layers").
* `<Name>_fossil_sites_2.obf`: the fossil-sites add-on (see "Extra layers").
* `<Name>_mineral_belt_2.obf`: the mineral belt add-on, only where the belt
  reaches the region (see "Extra layers").
* `geology.render.xml`: the field style (milestone 3).
* `ATTRIBUTION.md`: the Macrostrat citation and every source map used, with
  the number of units each supplied. Keep it with the OBF when you share it.
* `verify_report.txt`: confirms every unit made it into the map.

### Colorado, as built on 22 Nov 2026

* **47,746 units from 30 source maps.** USGS, NPS and Utah/Wyoming survey maps at
  1:24,000 to 1:250,000 where Macrostrat has them (the Front Range, the upper
  Arkansas valley, Rocky Mountain NP, the Fort Collins and Denver quadrangles,
  Great Sand Dunes, Florissant and the western border), and Tweto's 1:500,000
  Geologic Map of Colorado everywhere else. Those state-scale units say so on
  tap: "Mapped at state scale (about 1:500,000), so boundaries are approximate".
* **34,108 lines**: about 29,000 faults, 1,000 fold axes and 3,700 dikes,
  each kept only inside the area of the map it belongs to.
* **47,745 of 47,746 units are in the z15 index** (one 0.07 km² terrace
  deposit on the Wyoming line is dropped by OsmAndMapCreator). Units and faults
  are stored from zoom 6, and draw state-wide as long as the style starts
  drawing them at zoom 6 (the field style does). No separate overview file is
  needed.
* Each unit carries `geology:label`, an abbreviated name the field style draws
  on the map; a tap shows the full name and description.
* **74.7 MB.** Of that, about 60 MB is units, about 12 MB lines and 2 MB the
  zoom 6 to 8 level. The largest
  unit (Ogallala Formation, about 8,000 km²) survives as one object,
  so no grid clipping is needed.

### Colorado, clipped to the state border (26 Nov 2026)

Built with the outline clip and without the 13 source maps whose licence is
unclear (see `licences.json`):

* **46,050 units** (752 neighbouring-state polygons removed, 570 cut at the
  border), all 46,050 in the z15 index. 17 source maps supply units.
* **33,315 lines** (18 removed, 67 cut); **12,730 fault markers** (406 red,
  12,324 grey).
* Main file **78.2 MB**, mines add-on **29.5 MB** (47,010 sites; 92 outside
  removed), strike-and-dip add-on **25.1 MB** (23,151 measurements; 36 outside
  removed).
* Nothing outside the border: no object in any of the three files in a strip
  just outside each of the four borders, and every unit, line, fault marker
  and mine sits within 20 m of the outline. On a 250 m grid, 3 of 4.06
  million points inside the state fall on no unit.

### Why the file is this size

The 47,746 polygons share only 1,058 distinct descriptions. Storing the text
on every polygon at all four zoom levels, as the proof of concept did, made a
198 MB file. Now the description is stored only in the z13 and closer levels,
and polygons don't carry a second copy in `descrip`. So a tap shows the full
description from zoom 13 in, and name, age and lithology below that.
Geometry is not simplified beyond what OsmAndMapCreator does per zoom.

## What a build costs

Measured for Colorado on a 4-core machine:

| Step | Requests | Time | Peak memory |
|---|---|---|---|
| Fetch source maps (Macrostrat API) | 689, 585 MB | about 10 min | small |
| Fetch lines (Macrostrat vector tiles, z12) | 4,860, 32 MB cached | about 12 min | small |
| Merge, tag, convert, build, check | about 10 (gap fill) | about 6 min | 2.4 GB |

(Since 25 Nov 2026 the build streams and converts in pieces: Utah, about 3.5x
Colorado's units, peaks at 2.95 GB, so about 4 GB of RAM should cover any state; California is untested.)

So a first Colorado build takes about half an hour and needs about 4 GB of
RAM and 2 GB of disk. A rebuild from the cache takes about 6 minutes and
makes almost no requests. Downloads are cached in `raw/src/` (source maps)
and `raw/tiles/` (lines), shared by all regions, so neighbouring states reuse
each other's downloads. The Docker image is about 400 MB to download
(1.3 GB unpacked).

Most of the 585 MB is neighbouring state maps (New Mexico, Utah, Wyoming,
Oklahoma, Kansas) that touch Colorado's box. They are fetched whole, then cut
at the state border; only the parts that reach into Colorado are kept.

## If the build stops

The build checks its tools before it starts and names anything missing.
After that it exits with:

| Code | Meaning | What to do |
|---|---|---|
| 0 | done | |
| 1 | a build step failed | the messages above the error say which step and why |
| 2 | Macrostrat could not be reached, or is down | check the connection and rerun; finished downloads are kept |
| 3 | Macrostrat's API answered, but not the way the fetch expects | see below |

**Exit 3, "Macrostrat's API did not behave as this pipeline expects".**
The fetch relies on two behaviours of the Macrostrat v2 API that Macrostrat
doesn't document:

1. The polygons of one source map have consecutive `map_id`s.
2. `/geologic_units/map?map_id=a,b,c,...` returns the polygons for a list
   of ids (400 per request; the fetch drops to 100 and then 25 if long lists
   are refused).

The fetch checks both as it goes. It stops if a point query finds a polygon
that the id-list lookup then doesn't return, if a source map yields under 90%
of the polygons Macrostrat lists for it, or if a reply is missing expected
fields. Run `geology-build --check` to test the API without building
anything. If it fails, `scripts/01_fetch_sources.py` needs updating. Until
then, prebuilt maps still work and cached downloads still rebuild.

**Lines are optional.** If the tile server can't be reached, or its tiles no
longer carry a `lines` layer, the build warns and continues without faults and
folds. If some tiles fail, it warns how many; rerun to fetch just those.

Set `MACROSTRAT_API` or `MACROSTRAT_TILES` to point at a mirror.

## Extra layers (on by default since 23 Nov 2026)

| Layer | What the map gains | Option to skip | Colorado size |
|---|---|---|---|
| USGS Quaternary faults (Qfaults, public domain) | `fault:activity`, `fault:age`, `fault:slip_rate`, `fault:slip_sense`, `website` on faults; young faults drawn wider and brighter (Holocene and historic with a yellow casing); a "Quaternary fault ..." line first on the tap card | `--no-qfaults` | in the main file |
| PBDB fossil summaries (CC0) | `fossils`, `fossils:genera`, `fossils:collections` on units, and a "Fossils known from this formation in the region: ..." part on the unit tap card. No site locations (those are the fossil-sites add-on) | `--no-fossils` | in the main file |
| Macrostrat stratigraphic columns (CC BY 4.0) | "Above: ... \| Below: ... \| Thickness: ..." parts on the tap card of sedimentary units, matched by formation name to Macrostrat's regional column, with a note that the order is regional, not measured at that spot. A break of more than 1 Myr shows as "a gap in the record". Colorado: 19 columns, 7,870 polygons, 77% of the area of named sedimentary units | `--no-strat` | about +1.5 MB in the main file (59.4 to 60.8 MB on 29 Nov 2026) |
| USGS topo mine symbols (USMIN) + MRDS mineral sites (public domain) | a separate add-on file `<Name>_mines_2.obf`: mine symbols thinned by zoom (z13 mines only; z14 adds mills, placers and MRDS producers; z15 adits, shafts, pits, dumps and tailings; z16 prospects and other mineral sites), minerals on tap, and "Old mine opening: unstable ground and bad air. Do not enter." on every adit and shaft | `--no-mines` | 29.6 MB add-on |
| Strike and dip: USGS Front Range orientations (Horton and Caine 2019, public domain) + Macrostrat map points (CC BY 4.0) | a separate add-on file `<Name>_strike_dip_2.obf`: bedding, overturned bedding, foliation, vertical and horizontal symbols, pre-rotated, from z15, dip numbers from z17, the record on tap. Colorado: 23,192 measurements, 1,484 bedding and 90 overturned | `--no-strike-dip` | 7.5 MB add-on |
| Measured ages: USGS Geochron ver. 4.0 (public domain) | a separate add-on file `<Name>_ages_2.obf`: one point per dated-sample location, a clock on a dot coloured by the kind of age from z12, the age ("1.71 Ga") from z13, and on tap the age, method, rock, publication and sample. Colorado: 1,902 samples at 1,542 points | `--no-ages` | 2.5 MB add-on (0.9 MB zipped) |
| Fossil sites: Paleobiology Database collections (CC0), US Census county outlines (public domain) | a separate add-on file `<Name>_fossil_sites_2.obf`: well-located collections as site points (palaeontological-site icon from z11, names from z14); coarse records (placed by county or region) never as points, but on their formation's outcrop in their county (dotted outline and a marker) or on their county (marker only), and only where that is confident; sites PBDB flags as federal or National Park Service land on a blue-and-red marker with "PROTECTED SITE ..." first on the card. Colorado: 1,795 collections, 540 site points, 80 areas | `--no-fossil-sites` | about 2 MB add-on |
| Colorado Mineral Belt outline: USGS (Wilson 2017, public domain) | a separate add-on file `<Name>_mineral_belt_2.obf`, built only where the belt reaches the region: the belt's edge as a teal line from z6 (dashed where the source marks it uncertain), its name along the line from z8, and a marker about every 45 km from z11 whose tap opens a short description. Outline only, never a fill, so unit colours stay. Colorado: 4 lines, 31 markers | `--no-mineral-belt` | about 40 kB add-on |

Colorado on 23 Nov 2026: main file 77.8 MB (74.7 MB without faults and
fossils) and mines add-on 29.6 MB.

**Why mines are a separate file:** they would add about 38% to the main map,
most people need them only in mining districts, and the add-on can be
dropped, updated or rebuilt without touching the geology map. OsmAnd draws
both files together; the style's *Hide mines* and *Hide prospect pits*
switches (Map rendering > Hide) turn the symbols off.

Inputs: Qfaults is downloaded from USGS into `raw/qfaults/` (or pass
`--qfaults-zip`). The mine datasets are large and their hosts are often
blocked, so download them once and pass `--usmin` and `--mrds`; see
`mines/README.md`. If the mine inputs can't be found the build warns and
carries on without the add-on. Strike and dip fetches Macrostrat's map points
itself; the USGS Front Range file (sciencebase.gov, often blocked) is passed
with `--orientations-csv Structural_Orientations_CSV.zip` and without it the
add-on has the Macrostrat points only. See `strikedip/README.md`.
Measured ages need the USGS Geochron CSV files, downloaded in a browser
(ScienceBase answers scripts with a browser check) and passed with
`--geochron DIR_OR_ZIP`; without them the build warns and carries on without
the add-on. See `geochron/README.md`.
Fossil sites fetch from paleobiodb.org and the npm registry (county outlines)
and need this build's rock units, so they run after step 3; if PBDB can't be
reached the build warns and carries on without the add-on. See
`fossilsites/README.md`.
The mineral belt outline is downloaded from sciencebase.gov into
`raw/mineral_belt/`; if that fails the build warns and carries on without the
add-on. See `mineralbelt/README.md`.

## Release files and reference points

Two steps after the map build make the files published on the repository's
Releases page:

* `refimages/` places the reference points (formation photos, regional
  columns, stereonets, cross-sections, map explanation) and packs them as an
  OsmAnd `.osf`. Run `refimages/build.sh WORKDIR OUTDIR` with the inputs named
  at the top of the script, then `refimages/clip_osf.py` to drop points
  outside the state outline. The sourced photos and USGS sheet crops are in
  `refimages/sourced/`, with their authors, sources and licences in
  `sourced/CREDITS.md`. They keep their own licences (CC BY, CC BY-SA, CC0,
  public domain), not this repository's.
* `release/build_release.py OUT --inputs BUILD_DIR` zips the three OBFs,
  writes the thin `GeOsm_Colorado.osf` plugin (style, icon and download links
  under `--tag`), recolours the reference points and merges the attribution.
  Rebuilding Colorado v1 from the same inputs gives byte-identical map zips.

## How it works

1. `01_fetch_sources.py` lists Macrostrat's source maps
   (`/defs/sources?all&format=geojson`: footprint, scale and polygon count) and
   picks the large- and medium-scale maps whose footprint touches the region.
   For each one it finds a single `map_id` with a point query inside the
   footprint, then walks the id range in both directions, 400 ids per request,
   until the map runs out. Nothing is sampled, so no unit is missed however
   small. Around Boulder this finds 3,161 units where the proof of concept's
   400 m point grid found 1,606. Maps far larger than the region (the
   312,000-polygon national compilation, the North America map) are only used
   to fill gaps. Interpretive aeromagnetic "basement" maps are skipped.
2. `01b_fetch_lines.py` reads the `lines` layer of Macrostrat's carto vector
   tiles (the API has no lines endpoint) and joins tile pieces per `line_id`.
3. `02_merge.py` makes one seamless layer. Where maps overlap it keeps, in
   order: `--prefer` ids, then the larger scale, then the more detailed map,
   then the newest (see "Which map wins an overlap" below). Each
   polygon is cut by the area better maps already cover, pieces under 500 m²
   are dropped, and everything is clipped to the region. Gaps over 0.02 km²
   are filled by point queries against the national compilation.
   `outline.py clip` then cuts the result to the state border (step 2c) and
   recounts the units per source map, so `ATTRIBUTION.md` lists only maps
   that supply units inside the state.
4. `03_enrich.py` adds lithology names, an age string, `geology:class`,
   `geology:fill` (the Macrostrat colour snapped to the 216 web-safe colours, so
   the style can match it), the map scale and the source map name.
   `03b_lines.py` keeps faults, folds and dikes, only inside the area of the map
   they belong to, and names unnamed ones by type ("Normal fault (concealed)").
5. `04_normalise.sh` (GDAL) repairs geometry and sets the attribute set.
   `05_to_osm_split.py` writes OSM XML with negative ids (ogr2osm with
   `geology_translation_qfaults.py`). It feeds ogr2osm whole polygons in pieces
   of about 6 M vertices (`--piece-points`) and joins the results with ids
   carried across, so memory stays near 3 GB for any state. The merge and
   tagging steps stream their GeoJSON one feature at a time (`fcio.py`).
   Utah (173,364 units) builds in 2.95 GB; before this change it took 12.1 GB.
   `05_to_osm.sh` is the old one-piece converter.
6. `06_build_obf.sh` adds `osmand/geology_rendering_types.xml` to OsmAnd's stock
   types and runs OsmAndMapCreator. `07_verify_obf.sh` checks every unit is in
   the index. `08_attribution.py` writes `ATTRIBUTION.md`.

`style/make_style.py` generates `style/geology.render.xml`.

### Clipping to the state border

Added 26 Nov 2026 so a state's file holds that state only (a Colorado file
should carry no Utah or Wyoming survey polygons). `scripts/outline.py`:

* **Outline:** `outlines/<state>.geojson`. Colorado ships with the pipeline
  (7,519 vertices, 180 KB). For any other state it is downloaded once from
  USGS The National Map, Governmental Unit Boundaries
  (`GOVTUNIT_<State>_State_GPKG.zip`, about 85 MB; boundary from the US Census
  Bureau, public domain) and cached as `raw/outlines/<state>.geojson`. If the
  download fails the build stops; pass `--outline FILE` or `--no-clip`.
* **Units** are cut right after the merge (step 2c). Pieces under 500 m² that
  the cut leaves are dropped, like seam slivers.
* **Faults, folds and dikes** are cut after the Qfaults step (3e), so the
  fault tap markers, made from the lines in step 4, fall inside too.
* **Mines:** a site is kept if it lies inside the outline; mine areas are cut.
  `mines_report.json` says how many were left out.
* **Strike and dip:** a measurement is kept if its point lies inside; the
  symbol is kept whole. `strike_dip_report.json` has `outside_outline` per
  source, and a source left with no measurements is not credited.

Colorado, 26 Nov 2026: see "Colorado, clipped" under "What you get".

### Which map wins an overlap

One general rule, applied the same way everywhere (decided 23 Nov 2026):

1. `--prefer` ids first, if given.
2. Larger scale before smaller: every detailed (large-scale) map beats a
   state-scale map, so detailed polygons are never cut by the state map and a
   detailed-to-state seam is always the detailed map's own edge.
3. Within a scale, the more detailed map: where two maps overlap by more than
   1 km², the one with at least 25% more polygons inside the overlap wins
   (`--detail-margin 1.25`). Macrostrat gives only scale classes, not scale
   numbers, so polygon density stands in for scale.
4. Maps of about equal detail: the newest wins.

The pairwise results are turned into one order, so each place still gets
exactly one map. `--by-year` restores the older rule (scale, then newest).
In Colorado this changes two overlaps: Greater Denver (2003, 3,871 polygons)
now wins the 1,806 km² Golden to Boulder strip over Denver West (2008, 2,655),
and Westwater, UT wins a 297 km² strip on the Utah line over Southwestern
Colorado. The merge prints every overlap and why one map won it.

## Distributing prebuilt maps

Prebuilt OBFs are better hosted as GitHub Release assets (up to 2 GB per
file) than committed to the repository. Each OBF must ship with its
`ATTRIBUTION.md`. A state-sized file is roughly 50 to 100 MB, depending on
how much large-scale mapping the state has.

## Known limits

* Detail varies by place. Where only the 1:500,000 state map exists,
  boundaries can be hundreds of metres off.
* At a seam between two maps, unit boundaries don't line up and names change
  (each map keeps its own legend). Example seams in Colorado: 39.75, -106.00
  (west edge of the Denver West map), 39.50, -105.50 (its south edge), and the
  Great Sand Dunes NP outline at 37.75, -105.50. At all three the detailed map
  simply ends there, so they are accepted as they are. Since the overlap rule,
  -105.38 between 39.5 and 40.0 is also a seam (Greater Denver's west edge,
  inside Denver West's area).
* The field style must draw `geology=unit` from zoom 6 for the whole state to show.
* With another geology OBF of the same area installed (for example the Boulder
  test map), both draw, and colours shift where they overlap. Remove the older
  file.
* OsmAndMapCreator comes from OsmAnd's nightly build, the only build OsmAnd
  publishes. A change there could break step 6. Pass `--build-arg MC_URL=...`
  to the Docker build to pin a saved copy.
* `source` tags are written but OsmAnd doesn't index them. Attribution lives
  in `ATTRIBUTION.md` and this README.

## Improvement items

* **Seams between maps** (phone test, 22 Nov 2026): settled 23 Nov. Seams where
  a detailed map ends are accepted; overlaps follow the rule above. A tested
  but unused option (a "state map only" style view plus a dashed line where
  detailed mapping ends, +5.7 MB) was set aside and is not in this repository.

## Licence and attribution

Geologic map data: **Macrostrat** (https://macrostrat.org), CC BY 4.0.
Macrostrat asks to be cited as: Peters, S.E. et al. Macrostrat: a platform for
geological data integration and deep-time research. https://macrostrat.org,
accessed on (date). Macrostrat's API metadata states that all data are
CC BY 4.0. No rate limit or bulk-download policy was found in the API's
metadata; the fetch is serial and throttled anyway.

The original maps are the work of the USGS, the National Park Service, and
state geological surveys. Each build lists the ones it used, with authors,
publication, link and units supplied, in `ATTRIBUTION.md`. For Colorado the
main ones are:

- Tweto, O. (1979). Geologic Map of Colorado. USGS, 1:500,000. https://ngmdb.usgs.gov/Prodesc/proddesc_68589.htm
- Kellogg, K.S., et al. (2017). Geologic map of the upper Arkansas River valley region, north-central Colorado. USGS SIM 3382. https://doi.org/10.3133/sim3382
- Workman, J.B., et al. (2018). Geologic Map of the Fort Collins 30'×60' quadrangle. USGS SIM 3399. https://doi.org/10.3133/sim3399
- Kellogg, K.S., Shroba, R.R., Bryant, B., and Premo, W.R. (2008). Geologic Map of the Denver West 30'×60' Quadrangle. USGS SIM 3000. https://pubs.usgs.gov/sim/3000/
- Colton, R.B. (1976). Geologic Map of the Boulder-Fort Collins-Greeley Area. USGS I-855-G. https://pubs.usgs.gov/imap/855/G/
- Ruleman, C.A., et al. (2020). Geologic map of the Homestake Reservoir 7.5′ quadrangle. USGS SIM 3451. https://doi.org/10.3133/sim3451
- National Park Service GRE program (2006). Digital Geologic Map of Rocky Mountain National Park and Vicinity.
- Trimble, D.E., and Machette, M.N. (2003). Geologic Map of the Greater Denver Area. USGS I-856-H. https://pubs.usgs.gov/imap/i-856-h/
- and 22 more, listed in `ATTRIBUTION.md`.

**Licence status per source (checked 26 Nov 2026).** `licences.json` records the
licence, a status and the reason for every Macrostrat source map (by source_id),
every other dataset (Qfaults, PBDB, USMIN, MRDS, Horton and Caine, Macrostrat
map points and columns, us-atlas) and every reference picture. `08_attribution.py`
reads it, adds "Licence: ..." to each source line in `ATTRIBUTION.md`, and ends
the file with a "Licence status" section listing what isn't clear. A source_id
not in `licences.json` shows as "not yet checked", so a new region flags its new
maps by itself. `--refimages <catalogue.csv>` adds the reference-picture credits.

**Credits come from `licences.json` too.** Each `other_data` entry carries its
`cite` (with `{accessed}` for the access date) and `doc_url` beside its licence
check, and `scripts/attribution_lib.py` writes every credit line from them, so
`08_attribution.py` and `release/build_release.py` print the same text. A
dataset used without an entry stops the build. The file also holds the `code`
licence (GPL-3.0) and the `tools` the build runs (GDAL, ogr2osm,
OsmAndMapCreator, OpenJDK and Python libraries, with their licences), which
`ATTRIBUTION.md` lists in its opening "Licences" section: code, data and tools
each keep their own licence. `build_release.py` adds any of these sections a
build's `ATTRIBUTION.md` lacks (licences, strike and dip from
`strike_dip_report.json`, measured ages from `ages_report.json`, reference
pictures from `refimages/sourced/catalogue.csv`) instead of pasting a
hand-written file.

* USGS and NPS maps, Qfaults, USMIN, MRDS, Horton and Caine: public domain.
* Macrostrat compilation: CC BY 4.0. PBDB: CC0 (stated in its API header).
* **Unclear (no licence that allows redistributing a modified copy):** the Utah
  Geological Survey maps (source_id 30, 31, 46, 56, 65, 475), the Wyoming State
  Geological Survey maps (127, 149, 176, 183, and 176's 5 strike-and-dip points),
  New Mexico state map (467), Kansas surficial map (495, "All Rights Reserved"),
  Arizona state map (490). Macrostrat relabels them CC BY 4.0, but it can't grant
  more than the publisher did.
  **They are left out of builds by default** (decided 26 Nov 2026 for the public
  release): `01_fetch_sources.py` and `strikedip/fetch_points.py` skip every
  source_id with status "unclear" in `licences.json`, Tweto's public-domain state
  map (or the gap-fill compilation) covers their ground, and `03b_lines.py` drops
  their faults with their polygons. `--allow-unclear` on either script keeps them
  for private builds. Mark a map "clear" in `licences.json` once its publisher
  grants permission.
* **Likely clear:** Florissant NPS map (161, adapted from an unpublished
  University of Colorado map) and the Wyoming state map (471, USGS 1985, possibly
  the WSGS 2014 digital re-release).

The pipeline's own code in this folder can carry whatever licence the
project chooses. Region boxes derive from the us-atlas package (ISC licence;
US Census data, public domain).
