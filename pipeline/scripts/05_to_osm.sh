#!/bin/bash
# GeoPackage (units + unit_points) -> OSM XML via ogr2osm.
# ogr2osm assigns negative ids by default (no --positive-id), which keeps the
# file clear of real OSM ids. ogr2osm 1.2.1 must run on a Python that has GDAL
# bindings (python3 with GDAL bindings, e.g. Ubuntu python3-gdal); OGR2OSM_DIR points at
# the unpacked sdist if it is not pip-installed.
# --max-tag-length: Macrostrat descriptions run to ~2,800 chars; the default
# 255 would truncate them with "...".
# geology_translation_qfaults.py = the stock translation plus the fault:* tags
# where 03c_qfaults.py added qf_* columns (no change on lines without them).
# Usage: 05_to_osm.sh work/units.gpkg out/boulder_geology.osm
set -euo pipefail
IN=$1; OUT=$2
HERE=$(cd "$(dirname "$0")" && pwd)
PY=${PY:-python3}
OGR2OSM_DIR=${OGR2OSM_DIR:-/opt/o2o/ogr2osm-1.2.1}
PYTHONPATH="$OGR2OSM_DIR:$HERE" $PY -m ogr2osm -t "$HERE/${TRANSLATION:-geology_translation_qfaults.py}" --max-tag-length 10000 -f -o "$OUT" "$IN"
echo "nodes: $(grep -c '<node' "$OUT")  ways: $(grep -c '<way' "$OUT")  relations: $(grep -c '<relation' "$OUT")"
