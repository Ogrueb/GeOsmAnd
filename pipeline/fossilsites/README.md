# Fossil sites add-on (PBDB collections)

Pulls the Paleobiology Database (PBDB) fossil collections of a build area,
sorts them by how well each one is located, and builds them into a separate
add-on map, `<Name>_fossil_sites_2.obf`: well-located collections as site
points, coarse ones as areas (their formation's outcrop in their county, or
the county), each with the protected-land flag PBDB carries.

## Run it

`build.py` runs it after step 3 unless `--no-fossil-sites`. On its own:

```
fossilsites/build_fossil_sites.py colorado --units work/colorado_geology/enriched.geojson \
    --outline outlines/colorado.geojson
```

Steps: `fetch_fossil_sites.py` (three cached requests: PBDB `colls/list` with
`show=loc,prot,geo,strat,time,ref`, PBDB `occs/list` with `show=class,strat`,
and the us-atlas county outlines from the npm registry),
`prepare_fossil_sites.py` (classify, place, flag; writes GeoJSON and
`fossil_sites_report.json`), `make_fossil_osm.py` (OSM XML), then
`scripts/06_build_obf.sh` with `osmand/fossil_rendering_types.xml`.
`scripts/07e_verify_fossil_sites.sh` checks that every site and area marker
is in the map section and the POI index.

`prepare_fossil_sites.py` options: `--slack` (Myr in the age check, default
5), `--shared-point` (collections on one coordinate that make it a
study-area point, default 10), `--max-circle-km` (default 10),
`--simplify-m` (area outlines, default 30 m).

## Precision classes

PBDB's `prc` code is basis + precision. Basis: T stated in text, L nearby
landmark, P political unit, M estimated from map, U unpublished field data.
Precision: D degrees, M minutes, S seconds, 1-8 decimal places.

| Class | Rule | Drawn as |
|---|---|---|
| fine | S or 3+ decimals, basis not P | point, good to about 100 m |
| approx | M or 2 decimals, basis not P; or 10+ collections on one coordinate | point, good to 1-2 km |
| coarse | basis P, D, 1 decimal, no code, or geogscale "basin" | never a point: an area or nothing |

## Coarse records

Assigned only where it is confident:

1. **unit**: the collection names a formation (or group) and that formation
   is mapped, with overlapping ages (5 Myr slack), inside the area the record
   can lie in. That area is its stated county when the coordinate really lies
   in that county, or else an 8 km circle for a 1-decimal record not placed
   by political unit. Whole-degree records and political-unit records with
   no county are never placed (the region is too vague). Output: the formation's
   outcrop inside that county or circle, one feature per formation and county.
2. **county**: no formation, or it is not mapped there, but the county agrees
   with the coordinate: the county outline.
3. **none**: anything else. Not on the map; still counted in the
   per-formation summary on the unit card.

## Tags

Site points, `geology=fossil_site` plus `geological=outcrop` (so OsmAnd
indexes them as POIs and a tap opens the card with `description`). Each area
has a marker point, `geology=fossil_area_marker` plus `geological=outcrop`,
on the area's largest piece, with the area's name, description and protected
tags; a bare outline opens no card in OsmAnd. Area outlines are closed lines,
`geology=fossil_area`, `area=no`. County-wide areas have the marker only.

Fixed-value tags the style uses: `geology`, `protected` (yes/no),
`fossil:precision` (fine/approx/coarse), `fossil:area` (unit/county).

| Tag | Example |
|---|---|
| `name` | `Cope Quarry XII`; study-area points `Florissant fossils (52 sites)`; areas `DeBeque Formation, Garfield County` |
| `fossil:groups`, `fossil:genera` | same plain-language groups as the unit card |
| `fossil:collections` | PBDB collections behind the point or area |
| `geology:formation`, `age` | from PBDB |
| `protection:agency` | `FED` or `NPS` |
| `description` | protected-site warning first, then fossils, genera, formation, age, location precision, PBDB ids |
| `ref:pbdb`, `website` | PBDB collection numbers and a link |

Warnings at the start of `description`:

* NPS: "PROTECTED SITE (National Park Service): collecting any fossil is prohibited. ..."
* FED: "PROTECTED SITE (federal land): fossils here are protected by law. Vertebrate fossils may only be collected with a federal permit. ..."
* Areas: "PROTECTED SITES: n of the m collections in this area are on federal land. ..."

## Drawing (style/make_style.py, Hide fossil sites)

OsmAnd's palaeontological-site icon from z11, on a blue shield with a red rim
when protected and a green one otherwise (OsmAnd's shields have no magenta).
Site names from z14 and area names from z11, magenta when protected. Area
outlines dotted from z11, magenta when protected, brown otherwise. The stock
outcrop icon is turned off on these points.

## Colorado (Dec 2026)

1,795 collections in the state: 931 fine, 345 approx, 519 coarse. 540 site
points (collections on one spot merged), 273 of them on federal land and 17
in National Park Service areas. Coarse: 370 placed on their formation's
outcrop (58 areas), 58 on their county (22 markers), 91 left off. Add-on
about 1.8 MB.

## Caveats

* PBDB's protected flag is PBDB's own; for coarse records it was set from a
  rough coordinate and may be wrong either way.
* "Not flagged" does not mean collecting is allowed: state land and private
  land have their own rules.
* A few records name the wrong state (37 "Wyoming" collections lie in Moffat
  County, Colorado). The coordinate and county decide; the report lists them.

Data: Paleobiology Database (paleobiodb.org), CC0. US counties: US Census
Bureau via us-atlas, public domain. Rock units: Macrostrat, CC BY 4.0.
