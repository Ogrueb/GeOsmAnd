# Mine sites module (USMIN topo mine symbols + MRDS minerals)

Adds every mine symbol printed on USGS topo maps (adits, shafts, prospect
pits, quarries, dumps, mills) and every MRDS mineral site, with the minerals
reported there, as tagged points and areas for the geology OBF. Both
datasets are USGS public domain.

This is roadmap item E1, stage one: fetch, clip, tag and join, ending in a
tagged extract. It runs beside `build.py` and changes none of the shared
build code or the style. Map symbols, tap-card rules and wiring into
`build.py` wait until the v06 phone test passes (see "Not done yet").

## Run it

```
mines/build_mines.py colorado                     # -> out/colorado_mines/
mines/build_mines.py colorado --obf               # plus a mines-only test OBF
mines/build_mines.py colorado --usmin ~/Downloads/<usmin>.zip --mrds ~/Downloads/mrds-csv.zip
mines/build_mines.py --bbox -106.5 38.5 -105.5 39.5 --name sawatch_mines
```

Same Docker image and install as the main pipeline (GDAL, ogr2osm,
OsmAndMapCreator for `--obf`). Options: `--join-m 50` (merge distance),
`--min-grade D` (drop thinner MRDS records), `--data DIR`.

### Inputs

`fetch_mines.py` downloads both national files once into `raw/mines/`, shared by all
regions. If a host is blocked, download them in a browser and pass them
with `--usmin` / `--mrds`, or drop them into `raw/mines/`:

| Dataset | Where | File |
|---|---|---|
| USMIN prospect- and mine-related features from USGS topo maps, ver. 10.0 (Horton and San Juan 2016, rev. May 2023) | https://doi.org/10.5066/F78W3CHG | `USGS_TopoMineSymbols_ver10_Geodatabase.zip` (149 MB), under Attached Files. Not the ArcGIS map-service item |
| MRDS (Mason and Arndt 1996, USGS DS 20) | https://mrdata.usgs.gov/mrds/ | `mrds-csv.zip` |

Zips can stay zipped. A `.gdb` folder, `.shp`, `.gpkg` or the bare `mrds.csv` also work.

### Output (`out/<name>/`)

* `mines.gpkg`: layers `mine_points` and `mine_areas`; the columns are the OSM tags.
* `<name>.osm`: the same as OSM XML.
* `mines_report.json`: counts per USMIN feature type and the class it got,
  feature types no rule matched, MRDS counts by status and grade, and how
  many MRDS sites were merged into a topo symbol.
* `<Name>_2.obf` with `--obf`: a mines-only OBF for a phone check. Stock
  OsmAnd already draws and indexes adits, shafts, mines, quarries and spoil heaps.

## Tag plan

### USMIN topo symbols: `geology=mine_feature`

| Tag | From | Example |
|---|---|---|
| `mine:class` | Ftr_Type, by the table below | `adit` |
| `mine:type` | Ftr_Type, as a slug | `prospect_pit` |
| stock tag | by class (below) | `man_made=adit` |
| `name` | Ftr_Name, when it is a proper name; bare labels like "Tunnel", "Pit" or "Reclaimed" go in the description | `Little Jonny` |
| `direction` | Ftr_Azimuth, adits only, 0–359 | `135` |
| `source:date` | Topo_Date (first topo edition showing it) | `1950` |
| `ref:usmin` | layer name and OBJECTID (GDA_ID names the topo map, not the feature) | `TopoMine_Points:1234` |
| `resource` | pits whose type names the material | `gravel` |
| `description` | type, topo map and scale, date, remarks, safety note | |

| `mine:class` | Ftr_Type matches (case-insensitive) | Stock OsmAnd tag |
|---|---|---|
| `shaft` | shaft, air shaft (`mineshaft_type=air`) | `man_made=mineshaft` |
| `adit` | adit, tunnel, portal, mine entrance, drift | `man_made=adit` |
| `prospect` | prospect, prospect pit, trench | `historic=mine` |
| `dump` | tailings, dump, waste, spoil, slag | `man_made=spoil_heap` |
| `tailings_pond` | tailings pond, slimes or settling pond, salt evaporator | none |
| `pit` | open pit, strip, quarry, glory hole, gravel/sand/borrow/clay pit | `landuse=quarry` |
| `placer` | placer, hydraulic, dredge | `historic=mine` |
| `mill` | mill, smelter, plant, arrastra, kiln, ore bin or chute, tram, headframe | `historic=mine` |
| `mine` | mine, mining, diggings, workings | `historic=mine` |
| `other` | anything else (listed in the report) | none |

### MRDS sites: `geology=mineral_site`

| Tag | MRDS field | Example |
|---|---|---|
| `name` | site_name | `Little Johnny Mine` |
| `mineral:commodity` | commod1 (major) | `Gold;Silver` |
| `mineral:commodity:minor` | commod2 + commod3, less any major | `Lead;Zinc` |
| `mineral:ore` | ore | `Galena;Sphalerite` |
| `mineral:gangue` | gangue | `Quartz;Fluorite` |
| `mine:status` | dev_stat | `occurrence`, `prospect`, `producer`, `past_producer`, `plant` |
| `mine:operation` | oper_type | `underground`, `surface` |
| `deposit:type` | dep_type | `Polymetallic replacement` |
| `host_rock` | hrock_type (hrock_unit goes in the description) | `Dolomite` |
| `mrds:grade` | score, A (rich) to E (no references) | `B` |
| `ref:mrds`, `website` | dep_id, url | MRDS record page |
| stock tag | `geological=outcrop` for occurrences, else `historic=mine` | |
| `description` | status, commodities, ore, gangue, host, grade, claim note | |

### Same symbol at two map scales

The geodatabase has one layer per map scale (1:24,000, 1:48,000, 1:62,500),
and most symbols on the old 15-minute maps were drawn again on the
7.5-minute maps. A coarser-scale point is dropped when a finer-scale point of
the same `mine:class` is within 100 m (`--dedupe-m`), and a coarser area when
it overlaps a finer one of the same class. In Colorado that removes 6,866 of
7,857 1:62,500 points and 96 areas.

### MRDS records at one spot

Many MRDS records share one coordinate, such as a section centroid or a
deposit filed twice. OsmAndMapCreator keeps only one map point per spot, so
these are merged into one site. Lists are unioned, the most developed status
wins, other names go to `alt_name` and `ref:mrds` lists every id. Each record
keeps its own line in the description. In Colorado that is 2,467 records
merged into others.

### Join

Each MRDS site is merged into the nearest topo symbol within 50 m that no
closer site has taken. The symbol keeps its own tags and gains the MRDS
tags; a differing MRDS name goes to `alt_name`. Unmatched MRDS sites stay as
their own points. So a dump or adit shows its minerals, and there is one icon
per site instead of two.

### Tap text

Adits and shafts end with "Old mine opening: unstable ground and bad air. Do
not enter." Anything carrying MRDS data ends with "Reported to USGS; may be
on a private claim." Neither says collecting is allowed.

A merged adit reads:

> Adit | shown on the Leadville North 1:24,000 topo map (1950) | Past producer | Gold, Silver; minor Lead, Zinc | Ore: galena, sphalerite, native gold | Gangue: quartz, fluorite | Host: Dolomite (Leadville Limestone) | MRDS record grade B | Old mine opening: unstable ground and bad air. Do not enter. | Reported to USGS; may be on a private claim.

## Colorado, run on the real files (22 Nov 2026)

USMIN ver. 10.0 geodatabase plus `mrds-csv.zip`, Colorado box:

| | Count |
|---|---|
| USMIN symbols in the box | 43,351 points, 2,520 areas |
| after the cross-scale dedupe | 36,485 points, 2,424 areas |
| MRDS records in the box | 17,719, merged to 15,252 sites at distinct spots |
| MRDS sites merged into a topo symbol (within 50 m, median 18 m) | 4,635 |
| MRDS sites on their own | 10,617 |
| map points / areas in the OBF | 47,102 / 2,424 (all of them) |
| mines-only OBF | 27.4 MB |

Most common types: prospect pit 24,425, adit 10,562, mine shaft 3,988,
gravel pit 3,418, mine dump 778, quarry 714, open pit mine 623 (counts before
the dedupe). Every type has a rule. MRDS grades: A 48, B 1,441, C 1,203,
D 13,433, E 1,594; status: past producer 8,622, occurrence 4,178, producer
2,472, none 1,978, prospect 450, plant 19.

A 100 m join would merge 5,682 MRDS sites and 250 m 7,263, for more risk of
attaching minerals to the wrong pit in dense districts. 50 m stays the default.

## Tested on synthetic data

On synthetic data built by `test/make_synthetic.py` (USMIN points and
polygons in Albers as a zipped shapefile and a zipped file geodatabase, and
an MRDS CSV in the real 45-column layout with a cp1252 name): clip, type
rules, azimuth, join (2 merges at 20 m and 37 m, 1 standalone), the grade
filter, ogr2osm, and an OBF built with OsmAndMapCreator. All tags reached
the OBF map section, and the POI section indexed adit, mineshaft, quarry,
spoil_heap, historic_mine and outcrop with name, description and website.

Field names were checked against `USGS_TopoMineSymbols_ver10_DataDictionary.csv`
(OBJECTID, State, County, Ftr_Type, Ftr_Name, Ftr_Azimuth, Topo_Name, Topo_Date,
Topo_Scale, CompiledBy, Remarks, GDA_ID, ScanID); 10-character shapefile names
are accepted too. If a layer's names differ in a later release, the prepare
step says which layer it skipped and lists its fields.

## Not done yet (waits for v06)

* `osmand/mines_rendering_types.xml` is a ready category, not yet merged
  into `osmand/geology_rendering_types.xml` (`--obf` merges it into a temp
  copy only).
* Map symbols in `geology.render.xml` (adit with direction, shaft, prospect,
  dump), a toggle, and tap-card rules.
* A `--mines` option in `build.py` that adds the two layers to `units.gpkg`.
  The main `geology_translation.py` already passes them through unchanged.
* ATTRIBUTION lines for USMIN and MRDS.
* Dedupe against OSM's own `man_made=adit` features (they're in a different
  OBF, so they'd show as stacked icons).
