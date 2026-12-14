#!/bin/bash
# Confirm every belt line and marker reached the mineral belt add-on OBF: lines in the
# map section at z6 and z15, markers at z11 and z15 and in the POI index (which opens
# the tap card).
# Usage: 07f_verify_mineral_belt.sh out/<name>/<Name>_mineral_belt_2.obf out/<name>/mineral_belt_report.json
set -euo pipefail
OBF=$1; REP=$2; MC=${MC_DIR:-/opt/mc}
T=$(mktemp -d)
for z in 6 11 15; do
  "$MC/inspector.sh" -vmap -vmapobjects -zoom=$z "$OBF" 2>/dev/null > "$T/map$z.txt"
done
"$MC/inspector.sh" -vpoi "$OBF" 2>/dev/null > "$T/poi.txt"
python3 - "$T" "$REP" <<'PY'
import json, re, sys
T, rep = sys.argv[1:]
r = json.load(open(rep))["belt"]
def cnt(z, what):
    return len(re.findall(r"geology-%s\b" % what, open(f"{T}/map{z}.txt", encoding="utf-8", errors="replace").read()))
l6, l15, m11, m15 = cnt(6, "mineral_belt"), cnt(15, "mineral_belt"), cnt(11, "belt_point"), cnt(15, "belt_point")
m = re.search(r"\[outcrop \(([\d,]+)\)\]", open(f"{T}/poi.txt", encoding="utf-8", errors="replace").read())
poi = int(m.group(1).replace(",", "")) if m else 0
print(f"mineral belt: {r['lines']} lines, {r['markers']} markers")
print(f"map section: lines z6 {l6}, z15 {l15} (expected {r['lines']} each); markers z11 {m11}, z15 {m15}; "
      f"POI index outcrop entries: {poi} (expected {r['markers']} each)")
sys.exit(0 if l6 == l15 == r["lines"] and m11 == m15 == poi == r["markers"] else 1)
PY
rc=$?
rm -rf "$T"
exit $rc
