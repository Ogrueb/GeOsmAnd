#!/usr/bin/env python3
"""Thin the Quaternary fault tap points so markers don't crowd.

Several close strands of one fault (e.g. the Paradox Valley graben) each get
their own points, which piled up to 16 markers in a square km. A point is
dropped when an already kept point lies within --same-m metres on the same
fault (column grp: the Qfaults name, or the line piece), or within --other-m metres on any fault. Points are visited
longest fault first, so every fault keeps at least the points that are not
crowded by a longer one.

Usage: 04c_thin_points.py units.gpkg [--same-m 3000] [--other-m 500]

Defaults (v23 phone test): one marker per fault per screen at zoom 15
(a phone screen there is about 2 by 4 km).
"""
import argparse, math
from osgeo import ogr
from shapely.geometry import Point
from shapely.strtree import STRtree

ap = argparse.ArgumentParser()
ap.add_argument("gpkg")
ap.add_argument("--same-m", type=float, default=3000)
ap.add_argument("--other-m", type=float, default=500)
a = ap.parse_args()
ogr.UseExceptions()
ds = ogr.Open(a.gpkg, 1)
lay = ds.GetLayer("fault_points")
rows = []
for f in lay:
    g = f.GetGeometryRef()
    grp = f.GetField("grp") if f.GetFieldIndex("grp") >= 0 else None
    prio = f.GetField("prio") if f.GetFieldIndex("prio") >= 0 else 0
    rows.append((f.GetFID(), g.GetX(), g.GetY(), grp or f.GetField("name") or "", prio or 0))
if not rows:
    raise SystemExit
k = math.cos(math.radians(sum(r[2] for r in rows) / len(rows)))
P = [Point(x * k * 111320, y * 110574) for _, x, y, _, _ in rows]
count = {}
for r in rows:
    count[r[3]] = count.get(r[3], 0) + 1
# Quaternary faults first (prio 0), then the faults with the most candidates
order = sorted(range(len(rows)), key=lambda i: (rows[i][4], -count[rows[i][3]]))
tree = STRtree(P)
kept, drop = set(), []
r_max = max(a.same_m, a.other_m)
for i in order:
    p = P[i]
    crowded = False
    for j in tree.query(p.buffer(r_max)):
        if j in kept:
            d = p.distance(P[j])
            if d < a.other_m or (d < a.same_m and rows[j][3] == rows[i][3]):
                crowded = True
                break
    if crowded:
        drop.append(rows[i][0])
    else:
        kept.add(i)
for fid in drop:
    lay.DeleteFeature(fid)
ds = None
print(f"fault tap points: kept {len(kept)} of {len(rows)} (same fault {a.same_m:g} m, other faults {a.other_m:g} m apart)")
