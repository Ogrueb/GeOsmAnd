#!/bin/bash
# Reference points: features -> drawings -> catalogue -> placement (default, sparse) -> .osf
#   bash build.sh WORKDIR OUTDIR
# Needs the pipeline's tools (see ../README.md) plus Pillow and numpy.
# Inputs, passed as environment variables:
#   GEO_OBF        Colorado geology OBF (from ../build.py)
#   SD_OBF         strike-and-dip OBF (from ../strikedip/build_strikedip.py)
#   MINES_GPKG     mines.gpkg (from ../mines/prepare_mines.py)
#   COLUMNS_JSON   Macrostrat columns for the state: {col_id: {name, units: [...]}}, from
#                  https://macrostrat.org/api/units?col_id=... (CC BY 4.0)
#   SOURCED        folder whose images/ subfolder holds the sourced photos and USGS sheet crops named in
#                  catalogue_sourced.csv (override the CSV with SOURCED_CSV)
# Network: Macrostrat /columns (column outlines), cached in WORKDIR/raw/cols.json.
# Afterwards, clip the .osf to the state border with clip_osf.py.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); W=$(realpath -m "$1"); OUT=$(realpath -m "$2"); MC=${MC_DIR:-/opt/mc}
GEO=$(realpath "${GEO_OBF:?set GEO_OBF}")
SD=$(realpath "${SD_OBF:?set SD_OBF}")
MINES=$(realpath "${MINES_GPKG:?set MINES_GPKG}")
COLS=$(realpath "${COLUMNS_JSON:?set COLUMNS_JSON}")
SRC=$(realpath "${SOURCED:?set SOURCED}")
SRC_CSV=${SOURCED_CSV:-$HERE/catalogue_sourced.csv}
mkdir -p "$W/raw" "$OUT"; cd /
BB=-109.1,41.05,-102.0,36.95
[ -s "$W/raw/geo_z15.osm" ] || "$MC/inspector.sh" -vmap -vmapobjects -vmapcoordinates -osm -zoom=15 "-bbox=$BB" "$GEO" 2>/dev/null > "$W/raw/geo_z15.osm"
[ -s "$W/raw/sd_z15.osm" ] || "$MC/inspector.sh" -vmap -vmapobjects -vmapcoordinates -osm -zoom=15 "-bbox=$BB" "$SD" 2>/dev/null > "$W/raw/sd_z15.osm"
[ -s "$W/raw/cols.json" ] || curl -fsS -m 120 "https://macrostrat.org/api/columns?col_id=$(python3 -c "import json;print(','.join(json.load(open('$COLS'))))")&format=geojson&response=long" -o "$W/raw/cols.json"
python3 "$HERE/sd_extract.py" "$W/raw/sd_z15.osm" "$W/raw/sd.json"
python3 "$HERE/features.py" "$W/raw/features.pkl" --geo "$W/raw/geo_z15.osm" --sd "$W/raw/sd.json" \
  --mines "$MINES" --col-geom "$W/raw/cols.json" --col-units "$COLS"
python3 "$HERE/draw.py" "$W/raw/features.pkl" "$W/tier1"
python3 "$HERE/catalogue.py" "$OUT/catalogue.csv" --tier1 "$W/tier1/tier1.json" --sourced "$SRC_CSV" --sourced-dir "$SRC/images"
python3 "$HERE/place.py" "$W/raw/features.pkl" "$OUT/catalogue.csv" "$W/default" ${DEFAULT_OPTS:---split layer --merge-column-km 5} --title "Geology reference points (pilot, default)"
python3 "$HERE/place.py" "$W/raw/features.pkl" "$OUT/catalogue.csv" "$W/sparse" ${SPARSE_OPTS:---belt-km 20 --spacing-km 80 --merge-km 2 --min-belt-km2 10 --split layer --merge-column-km 8} --title "Geology reference points (pilot, sparse)"
for v in default sparse; do
  python3 "$HERE/make_osf.py" "$W/$v" "$OUT/geology_refpoints_$v.osf" --catalogue "$OUT/catalogue.csv" --media "$W/tier1/media" --media "$SRC/images"
  mkdir -p "$OUT/$v"; cp "$W/$v"/placement_report.json "$W/$v"/belts.csv "$W/$v"/points.geojson "$OUT/$v/"
done
mkdir -p "$OUT/drawings"; cp "$W/tier1/media"/*.png "$OUT/drawings/"
echo "Done: $OUT"
