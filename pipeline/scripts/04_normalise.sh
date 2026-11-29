#!/bin/bash
# Normalise enriched Macrostrat polygons with GDAL and derive tap points.
#  - reproject to WGS84 (EPSG:4326), repair geometry, clip to the county bbox
#  - keep only the attribute set used downstream
#  - polygons -> work/units.gpkg layer "units"
#  - one point per polygon (ST_PointOnSurface, which is the centroid when the
#    centroid falls inside, and is always inside the polygon) -> layer "unit_points"
# Set POINTS=1 to add a point per unit (stock-style outcrop POI and search by
# name; about +45 MB for Colorado). Polygon taps already show the description.
# Usage: 04_normalise.sh work/enriched.geojson work/units.gpkg W S E N
set -euo pipefail
# FOSSILS=1: also carry fossils, fossils_genera, fossils_n from 03c_fossils.py
FC=""; [ "${FOSSILS:-0}" != 0 ] && FC=",fossils,fossils_genera,fossils_n"
# STRAT=1: also carry strat_order (card text) from 03f_strat_order.py
[ "${STRAT:-0}" != 0 ] && FC="$FC,strat_order"
IN=$1; OUT=$2; W=$3; S=$4; E=$5; N=$6
rm -f "$OUT"
ogr2ogr -f GPKG "$OUT" "$IN" -nln units_raw -t_srs EPSG:4326 -makevalid \
  -clipdst "$W" "$S" "$E" "$N" -nlt PROMOTE_TO_MULTI \
  -select map_id,source_id,name,strat_name,age,age_ma,lith,descrip,color,fill,geology_class,scale,source_map$FC
# makevalid/clip can yield GeometryCollections; keep only the polygon parts
ogr2ogr -f GPKG -update "$OUT" "$OUT" -nln units -nlt MULTIPOLYGON -dialect SQLite -sql \
  "SELECT CastToMultiPolygon(CollectionExtract(geom, 3)) AS geom, 'unit' AS kind, map_id, source_id, name, strat_name, age, age_ma, lith, descrip, color, fill, geology_class, scale, source_map${FC//,/, } FROM units_raw WHERE CollectionExtract(geom, 3) IS NOT NULL"
ogrinfo "$OUT" -sql "DROP TABLE units_raw" >/dev/null
# lines (faults, folds, dikes) from 03b_lines.py, if present.
# QF_COLS (set by build.py when 03c_qfaults.py ran) adds the qf_* columns.
LINES=${LINES:-$(dirname "$IN")/lines.geojson}
if [ -s "$LINES" ] && [ "$(ogrinfo -so "$LINES" lines 2>/dev/null | grep -c 'Feature Count: [1-9]')" = 1 ]; then
  ogr2ogr -f GPKG -update "$OUT" "$LINES" -nln lines -nlt MULTILINESTRING -t_srs EPSG:4326 \
    -sql "SELECT kind, fold, overturned, certainty, name, descrip, source_id, line_id${QF_COLS:-} FROM lines"
  ogrinfo -so "$OUT" lines | grep -E "Feature Count"
  # Fault tap points, indexed as POIs: phone tests showed OsmAnd opens a card
  # only for POIs and area names, not for lines, line labels or plain map
  # points. Candidates every 1.5 km along each fault (the middle of short
  # ones; pieces under 300 m skipped unless Quaternary), then 04c_thin_points.py
  # keeps about one per fault per screen at zoom 15. Quaternary faults (Qfaults)
  # come first and group by name; other faults group by line piece.
  QS=${QF_COLS:+qf_source}; QS=${QS:-NULL}
  ogr2ogr -f GPKG -update "$OUT" "$OUT" -nln fault_points -nlt POINT -explodecollections -dialect SQLite -sql \
    "SELECT COALESCE(CASE WHEN ST_Length(geom) > 0.02 THEN ST_Line_Interpolate_Equidistant_Points(ST_LineMerge(geom), 0.0135) END,
                     Line_Interpolate_Point(ST_GeometryN(geom, 1), 0.5)) AS geom,
            'fault_point' AS kind, name, descrip, certainty, source_id, line_id${QF_COLS:-},
            CASE WHEN $QS IS NOT NULL THEN 0 ELSE 1 END AS prio,
            CASE WHEN $QS IS NOT NULL THEN 'Q' || name ELSE 'L' || line_id END AS grp
       FROM lines WHERE kind = 'fault' AND (ST_Length(geom) > 0.0027 OR $QS IS NOT NULL)"
  ${PY:-python3} "$(dirname "$0")/04c_thin_points.py" "$OUT"
fi
ogrinfo -so "$OUT" units | grep -E "Feature Count|Extent"
if [ "${POINTS:-0}" != 0 ]; then
ogr2ogr -f GPKG -update "$OUT" "$OUT" -nln unit_points -dialect SQLite -sql \
  "SELECT ST_PointOnSurface(geom) AS geom, 'unit_point' AS kind, map_id, source_id, name, strat_name, age, age_ma, lith, descrip, color, fill, geology_class, scale, source_map${FC//,/, } FROM units WHERE ST_Area(geom) > 0"
ogrinfo -so "$OUT" unit_points | grep -E "Feature Count"
fi
