# Strike and dip add-on

Measured bedding and foliation as map symbols, in a separate file
`<Name>_strike_dip_2.obf` beside the geology map. `build.py` builds it unless
`--no-strike-dip`; on its own:

    python3 strikedip/build_strikedip.py colorado --csv Structural_Orientations_CSV.zip

The geology style draws it (from `geology_v19.render.xml` on; Configure map >
Map rendering > Hide > **Hide strike and dip** turns it off). No style change
is needed for new data.

## Sources

| Source | Licence | Colorado | Notes |
|---|---|---|---|
| Horton and Caine 2019, USGS data release doi:10.5066/P96RZ6H8 (`Planar_Features.csv` in `Structural_Orientations_CSV.zip`) | public domain | 18,291 of 19,033 rows used (veins, dikes, faults, joints, axial and hinge surfaces skipped) | 24 Front Range maps, Precambrian rocks, so almost all foliation (2 bedding, 43 overturned graded bedding). Each row names its quad and unit, which the tap card shows. sciencebase.gov is often blocked from build machines: download in a browser and pass `--csv`, or drop it in `raw/strikedip/` |
| `sources.json` point layers (added 29 Nov 2026), downloaded into `raw/strikedip/` on first use | public domain | Golden test box: 106 bedding | **USGS OFR 03-25** (Trimble and Machette 1979, greater Denver, 1:100k): 401 bedding points, 34 of them overturned, along the hogback from Morrison to Boulder. It is the only open bedding source around Golden. **OFR 03-24** (Colton 1978, Boulder–Fort Collins–Greeley): 112. **NPS Geologic Resources Inventory** attitude layers: Colorado NM 466 (USGS I-2740, MF-2363), Dinosaur 1,169 (USGS GQ maps), Black Canyon/Curecanti 8,347 (USGS GQ maps and I-584; the CGS OF-06-04 and Western State College rows are left out), Medano Pass 220. These counts are rows before the type filter. The OFRs have no .prj, so `sources.json` gives `srs` (NAD27 UTM 13N). All of them use the right-hand rule (checked against regional dips) |
| Macrostrat map points, `/geologic_units/map/points?source_id=N` | CC BY 4.0 | 4,901 | Upper Arkansas valley (Kellogg et al. 2017, SIM 3382): 2,410, of them 985 bedding. Fort Collins 30'x60' (Workman et al. 2018, SIM 3399): 2,450 after 113 duplicates of the CSV were dropped, 475 bedding, 27 overturned. Vermejo Peak (NM/CO line): 36. Baggs (WY/CO line): 5 |

Every Macrostrat source map whose footprint touches the box is asked for its
points; most maps have none. On 23 Nov 2026 the Homestake Reservoir quad
(source_id 294) answered "Something went wrong" each time and is skipped
with a warning; it will be picked up when Macrostrat answers.

Order matters: sources are listed most detailed first (the CSV, then the
1:24k `sources.json` layers, then large- then small-scale Macrostrat maps, then
the 1:100k `sources.json` layers). `--no-local` leaves the `sources.json` layers out. A measurement within 150 m of one from an
earlier source with strike and dip both within 10 degrees is a duplicate
and dropped (113, all Fort Collins vs the CSV's Masonville/Drake quads).

## Symbols

`orientation.py` (was `01d_orientation.py` in `geology-strike-dip/`) builds
every symbol as real, pre-rotated geometry because OsmAnd styles can't
rotate icons:

* strike line 60 m; bedding: 18 m tick down-dip; overturned bedding: tick
  plus a 12 m bar; foliation: filled triangle (16 m) plus its outline as a
  line, because OsmAnd on the phone skips small polygons; vertical: tick on
  both sides; horizontal: a cross;
* a point at each measurement: the style draws OsmAnd's tiny bollard dot on
  it and the dip label ("64°", from z16) under it. That dot and label are
  the tap target, with the card "Bedding, dip 24° SW", details "Strike 114°,
  dip 24° toward 204° (SW); in <unit>; from <source>".

Round v18 (24 Nov 2026) showed why: OsmAnd opens a card only from a drawn
icon or a point label. The v15 build's invisible tap squares and its labels
along invisible lines did nothing, symbols showed only from z16 and the
foliation triangles only from z20. Sizes went up by half and the triangle
got an outline line (style geology_v19 and later). From v20 each point is
also tagged geological=outcrop, so it is in the POI index (cards have only
ever opened for POIs and area names); the style switches the stock outcrop
icon off for them. That triples the file (25 MB for Colorado).

All of it is stored from z15 only (25 MB for Colorado with the POI index, 23,192 measurements).
Measurements that share an exact location with another (31 in Colorado)
share one point.

## Files

| File | What |
|---|---|
| `build_strikedip.py` | runs the steps below; `--csv`, `--no-macrostrat`, `--out`, `--no-obf` |
| `fetch_points.py` | finds the inputs, caches Macrostrat answers in `raw/strikedip/`, writes `inputs.json` |
| `orientation.py` | records -> symbol GeoJSON, duplicate check, `strike_dip_report.json` |
| `strikedip_translation.py` | ogr2osm tags |
| `osmand/strikedip_rendering_types.xml` | the OBF tag types, appended to the shared file for this build only |
| `../scripts/07c_verify_strikedip.sh` | counts symbols in the OBF against the report |
