#!/bin/bash
# Confirm every strike-and-dip measurement reached the add-on OBF (z15 level).
# Measurements that share an exact location with another one (two readings at
# one station) share one point, so the count can be a little lower.
# Usage: 07c_verify_strikedip.sh out/<name>/<Name>_strike_dip_2.obf out/<name>/strike_dip_report.json
set -euo pipefail
OBF=$1; REP=$2; MC=${MC_DIR:-/opt/mc}
T=$(mktemp -d)
"$MC/inspector.sh" -vmap -vmapobjects -zoom=15 "$OBF" 2>/dev/null > "$T/map.txt"
"$MC/inspector.sh" -vmap -vmapobjects -zoom=14 "$OBF" 2>/dev/null > "$T/map14.txt"
python3 - "$T" "$REP" <<'PY'
import json, re, sys
T, rep = sys.argv[1:]
r = json.load(open(rep))
m = open(f"{T}/map.txt", encoding="utf-8", errors="replace").read()
c = {k: len(re.findall(r"[\[ ]geology-" + k + r" \(", m)) for k in
     ("dip_point", "strike", "dip_tick", "dip_bar", "dip_triangle", "dip_outline")}
bed = len(re.findall(r"geology:orientation-(?:bedding|overturned)\(", m))
low = len(re.findall(r"geology-(?:dip_point|strike|dip_)", open(f"{T}/map14.txt", errors="replace").read()))
print(f"strike and dip: {r['measurements']} measurements ({', '.join(f'{k} {v}' for k, v in r['by_kind'].items())})")
print("z15 map section: " + ", ".join(f"{k} {v}" for k, v in c.items()) + f"; bedding pieces {bed}")
print(f"objects below z15: {low} (expected 0)")
PY
rm -rf "$T"
