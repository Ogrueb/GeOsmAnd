#!/bin/bash
# Confirm every mine point and area reached the mines add-on OBF.
# Usage: 07b_verify_mines.sh out/<name>/<Name>_mines_2.obf work/<name>_mines/mines.gpkg
set -euo pipefail
OBF=$1; GPKG=$2; MC=${MC_DIR:-/opt/mc}
T=$(mktemp -d)
"$MC/inspector.sh" -vmap -vmapobjects -zoom=15 "$OBF" 2>/dev/null > "$T/map.txt"
"$MC/inspector.sh" -vpoi -vpoiobjects "$OBF" 2>/dev/null > "$T/poi.txt"
python3 - "$T" "$GPKG" <<'PY'
import re, sys, sqlite3
T, g = sys.argv[1:]
c = sqlite3.connect(g)
npt = c.execute("select count(*) from mine_points").fetchone()[0]
nar = c.execute("select count(*) from mine_areas").fetchone()[0]
m = open(f"{T}/map.txt", encoding="utf-8", errors="replace").read()
objs = re.findall(r"^(Way|Point|Multipolygon|Area)\b(.*?)\] id -?\d+ osmid -?\d+$", m, re.S | re.M)
pts = sum(k == "Point" and ("geology-mine_feature" in b or "geology-mineral_site" in b) for k, b in objs)
ars = sum(k != "Point" and "geology-mine_feature" in b for k, b in objs)
safe = sum("Do not enter" in b for k, b in objs)
mrds = sum("mineral:commodity(" in b and "mine:class-" in b for k, b in objs)
print(f"mines GeoPackage: {npt} points, {nar} areas")
print(f"z15 map section: {pts} points, {ars} areas; {safe} carry the 'Do not enter' note; "
      f"{mrds} topo symbols carry MRDS minerals")
p = open(f"{T}/poi.txt", encoding="utf-8", errors="replace").read()
print("POI section (searchable): " + ", ".join(f"{t} {len(re.findall(r': ' + t + r' ', p))}" for t in
      ("adit", "mineshaft", "historic_mine", "quarry", "spoil_heap", "outcrop")))
PY
rm -rf "$T"
