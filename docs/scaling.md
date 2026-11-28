# Building large states

Measured on a 4-core, 15 GB cloud machine with no swap, OsmAndMapCreator at its default `-Xmx4g`,
in November 2026.

## Utah as the test case

Utah is about 3.6 times Colorado: 173,364 units from 48 source maps, 13.7 million OSM nodes.
(The Utah build was a test only. It is not published, because the Utah Geological Survey's reuse
terms haven't been checked.)

Before the pipeline streamed its intermediate files, the build peaked at **12.1 GB**, almost the
whole machine. ogr2osm (step 5) was the limit, at about 0.9 KB per node, with the merge step second.
After the changes below, the same build peaks at **2.95 GB**. The map is unchanged: the same units
and lines, identical vertex counts and areas, and the same verify report (OBF 269.2 MB, +25 KB).

| Step | Before: time / peak | After: time / peak |
|---|---|---|
| 1 fetch source maps (1,093 requests) | 20:08 / 1.40 GB | same |
| 1b fetch line tiles | 11:24 / 0.34 GB | same |
| 2 merge | 14:02 / 8.28 GB | 13:12 / 2.19 GB |
| 3 enrich | 1:28 / 5.63 GB | 0:29 / 0.03 GB |
| 3d fossils | 1:25 / 5.60 GB | 0:36 / 0.05 GB |
| 3b lines | 3:13 / 5.61 GB | 2:57 / 1.20 GB |
| 5 OSM XML | 5:29 / 12.08 GB | 5:36 / 2.95 GB |
| 6 OsmAndMapCreator | 10:37 / 1.79 GB | 9:28 / 2.36 GB |

Add-ons for Utah: mines 22.0 MB, strike and dip 6.3 MB. A rebuild from the download cache takes about 35 minutes.

What changed:

1. **OSM conversion in pieces** (`scripts/05_to_osm_split.py`). Units are split into runs of
   consecutive features of about 6 million vertices each (`--piece-points`). Polygons are never cut.
   Each run goes through ogr2osm, the id counter is carried from piece to piece, and the pieces are
   joined by streaming nodes, then ways, then relations. A vertex on a border between pieces is
   written twice, which doesn't change the OBF.
2. **Streaming intermediate files** (`scripts/fcio.py`). The merged and enriched GeoJSON files are
   written and read one feature per line. They are still ordinary GeoJSON for GDAL.
3. **The merge no longer caches every source map** (`02_merge.py`). It reads each map in turn and
   streams kept polygons to disk.

Memory in steps 3 to 5 no longer grows with the size of the state. The merge still grows slowly.
California (about 230,000 units) should stay under about 4 GB. OsmAndMapCreator's 4 GB heap is the
next ceiling.

## One file per state

Splitting a state into several download files was tested and not adopted. Giving each unit, whole,
to the band holding its inside point leaves no gaps or overlaps between the parts, and with all
parts installed the map is the same. But each part alone has a ragged edge, with large
state-scale units sticking out by up to 1.9°. Since streaming solves the memory problem, splitting
would only be a choice about download size.

## A state-scale edition

`build.py --scales medium` builds from the published state maps only (for Colorado, Tweto 1979 at
1:500,000, plus the neighbouring state maps at the border).

| | State map, 1:500,000 | Detailed maps, 1:24,000 to 1:250,000 |
|---|---|---|
| Units | 10,218 | 47,746 |
| Lines | 9,123 | 34,108 |
| OBF | 18.3 MB | 77.8 MB |
| Build from cache | about 3 min | about 6 min |
| Peak memory | 1.27 GB | 2.4 GB |

Known flaw: with `--scales medium`, large-scale maps can still enter through gap filling (38
polygons outside Colorado did). Gap fill should only use maps at or below the chosen scale.
