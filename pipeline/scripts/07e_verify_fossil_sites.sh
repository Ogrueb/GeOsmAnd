#!/bin/bash
# Confirm every fossil site and area marker reached the fossil-sites add-on OBF,
# in the map section (z11 and z15) and in the POI index (which opens the tap card).
# Usage: 07e_verify_fossil_sites.sh out/<name>/<Name>_fossil_sites_2.obf out/<name>/fossil_sites_report.json
set -euo pipefail
OBF=$1; REP=$2; MC=${MC_DIR:-/opt/mc}
T=$(mktemp -d)
"$MC/inspector.sh" -vmap -vmapobjects -zoom=11 "$OBF" 2>/dev/null > "$T/map11.txt"
"$MC/inspector.sh" -vmap -vmapobjects -zoom=15 "$OBF" 2>/dev/null > "$T/map15.txt"
"$MC/inspector.sh" -vpoi "$OBF" 2>/dev/null > "$T/poi.txt"
python3 - "$T" "$REP" <<'PY'
import json, re, sys
T, rep = sys.argv[1:]
r = json.load(open(rep))
want = r["site_points"] + r["area_markers"]
def cnt(f):
    t = open(f"{T}/{f}", encoding="utf-8", errors="replace").read()
    return len(re.findall(r"geology-fossil_site\b", t)) + len(re.findall(r"geology-fossil_area_marker\b", t))
z11, z15 = cnt("map11.txt"), cnt("map15.txt")
m = re.search(r"\[outcrop \(([\d,]+)\)\]", open(f"{T}/poi.txt", encoding="utf-8", errors="replace").read())
poi = int(m.group(1).replace(",", "")) if m else 0
print(f"fossil sites: {r['site_points']} site points, {r['area_markers']} area markers "
      f"({r['collections']} PBDB collections; precision {r['precision']})")
print(f"map section: z11 {z11}, z15 {z15}; POI index outcrop entries: {poi} (expected {want} each)")
sys.exit(0 if z11 == z15 == poi == want else 1)
PY
rc=$?
rm -rf "$T"
exit $rc
