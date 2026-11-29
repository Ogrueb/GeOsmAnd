#!/bin/bash
# Confirm geology attributes survived into the OBF.
# Dumps map objects at z15 (polygons + points) and the POI section, then counts
# objects and checks that every map_id from the GeoPackage is present with tags.
# Usage: 07_verify_obf.sh out/Boulder_geology_2.obf work/units.gpkg
set -euo pipefail
OBF=$1; GPKG=$2; MC=${MC_DIR:-/opt/mc}
T=$(mktemp -d)
"$MC/inspector.sh" -vmap -vmapobjects -zoom=15 "$OBF" 2>/dev/null > "$T/map.txt"
"$MC/inspector.sh" -vmap -vmapobjects -zoom=9 "$OBF" 2>/dev/null > "$T/z9.txt"
"$MC/inspector.sh" -vpoi -vpoiobjects "$OBF" 2>/dev/null > "$T/poi.txt"
ogrinfo -q -dialect SQLite -sql "SELECT map_id FROM units" "$GPKG" | awk -F'= ' '/map_id/{print $2}' | sort -u > "$T/ids.txt"
python3 - "$T" <<'PY'
import re, sys
T = sys.argv[1]
ids = set(open(f"{T}/ids.txt").read().split())
m = open(f"{T}/map.txt", encoding="utf-8", errors="replace").read()
# objects start with "Way " or "Point " and end with "] id <n> osmid <n>"
objs = re.findall(r"^(Way|Point|Multipolygon|Area)\b(.*?)\] id -?\d+ osmid -?\d+$", m, re.S | re.M)
def refs(kind, tag):
    return {re.search(r"ref:macrostrat\(\d+\) - (\d+)", b).group(1)
            for k, b in objs if k == kind and tag in b and "ref:macrostrat" in b}
units = set().union(*(refs(k, "geology-unit (") for k in ("Way", "Multipolygon", "Area")))
pts = refs("Point", "geology-unit_point")
need = ["name(", "age(", "lith(", "description(", "geology:class-"]
full = sum(all(n in b for n in need) for k, b in objs if "geology-unit" in b)
print(f"GeoPackage units: {len(ids)}")
print(f"z15 map section: {len(objs)} objects, {full} carry name+age+lith+description+class")
print(f"  polygons (geology=unit) covering {len(units & ids)}/{len(ids)} map_ids")
if pts: print(f"  points (geology=unit_point) covering {len(pts & ids)}/{len(ids)} map_ids")
missing = ids - units
if missing: print("  map_ids with no polygon at z15:", sorted(missing)[:20])
big = open(f"{T}/z9.txt", encoding="utf-8", errors="replace").read()
z9 = set(re.findall(r"ref:macrostrat\(\d+\) - (\d+)", big))
print(f"z9 map section: {len(z9)} units drawn (small units are left out at low zoom by design)")
qf = sum("fault:activity" in b for k, b in objs)
fo = sum("fossils(" in b for k, b in objs)
so = sum("Order from Macrostrat" in b for k, b in objs)
if qf: print(f"  faults with a Qfaults age (fault:activity): {qf}")
if fo: print(f"  units with a fossil summary (fossils): {fo}")
if so: print(f"  units with stratigraphic order (Above/Below/Thickness): {so}")
p = open(f"{T}/poi.txt", encoding="utf-8", errors="replace").read()
if "outcrop" in p: print(f"POI section: {p.count('outcrop')} outcrop entries mentioned; with description: {len(re.findall(r'description', p))}")
PY
rm -rf "$T"
