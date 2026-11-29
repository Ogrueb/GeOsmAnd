#!/bin/bash
# Confirm every dated-sample point reached the measured-ages add-on OBF, in the
# map section (z12 and z15) and in the POI index (which opens the tap card).
# Usage: 07d_verify_ages.sh out/<name>/<Name>_ages_2.obf out/<name>/ages_report.json
set -euo pipefail
OBF=$1; REP=$2; MC=${MC_DIR:-/opt/mc}
T=$(mktemp -d)
"$MC/inspector.sh" -vmap -vmapobjects -zoom=12 "$OBF" 2>/dev/null > "$T/map12.txt"
"$MC/inspector.sh" -vmap -vmapobjects -zoom=15 "$OBF" 2>/dev/null > "$T/map15.txt"
"$MC/inspector.sh" -vpoi "$OBF" 2>/dev/null > "$T/poi.txt"
python3 - "$T" "$REP" <<'PY'
import json, re, sys
T, rep = sys.argv[1:]
r = json.load(open(rep))
cnt = lambda f: len(re.findall(r"geology-dated_sample", open(f"{T}/{f}", encoding="utf-8", errors="replace").read()))
z12, z15 = cnt("map12.txt"), cnt("map15.txt")
m = re.search(r"\[outcrop \(([\d,]+)\)\]", open(f"{T}/poi.txt", encoding="utf-8", errors="replace").read())
poi = int(m.group(1).replace(",", "")) if m else 0
print(f"measured ages: {r['samples']} samples, {r['ages']} ages at {r['points']} points")
print(f"map section: z12 {z12}, z15 {z15}; POI index outcrop entries: {poi} (expected {r['points']} each)")
sys.exit(0 if z12 == z15 == poi == r["points"] else 1)
PY
rc=$?
rm -rf "$T"
exit $rc
