#!/usr/bin/env python3
"""Read the map features the placement build matches against, into one pickle.

  features.py OUT.pkl --geo GEO.osm --sd SD.json --mines MINES.gpkg \
              --col-geom COLS.json --col-units macrostrat_co_columns.json

Inputs
  GEO.osm     inspector -osm output of the Colorado geology OBF (zoom 15):
              units (polygons), faults and Qfault lines
  SD.json     strike-dip measurements (sd_extract.py from the strike-dip OBF)
  MINES.gpkg  geology-mines/mines.gpkg (mine_points: name, ref:mrds, description)
  COLS.json   Macrostrat /columns?format=geojson answer (column outlines)
  macrostrat_co_columns.json  column units (geology-diagrams/pipeline)

Output pickle: dict with
  units:  list of dict(id, name, label, strat, age, agema, color, cls, geom, col)
  faults: list of dict(id, name, qfault, geom)            (Qfault lines only)
  mines:  list of dict(id, name, mrds, lat, lon, quad)
  sd:     list of measurements (lat, lon, kind, strike, dip, dipdir, quad, unit, source)
  cols:   dict col_id -> dict(name, geom (clipped to the state), units (sorted young->old))
"""
import argparse, json, pickle, re, sys
from shapely.geometry import Polygon, MultiPolygon, LineString, Point, shape, box
from shapely.ops import unary_union
from shapely.strtree import STRtree
from shapely.validation import make_valid

TAG = re.compile(r"<tag k='([^']*)' v='(.*)' ?/>")


def unesc(v):
    for a, b in (("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'), ("&apos;", "'"), ("&amp;", "&")):
        v = v.replace(a, b)
    for a, b in (("&lt;", "<"), ("&gt;", ">"), ("&amp;", "&")):
        v = v.replace(a, b)
    return v


def norm(s):
    """Formation-name key shared with geology-diagrams/pipeline/diagrams.py."""
    s = (s or "").lower()
    s = re.sub(r"\b(formation|fm|group|gp|member|mbr|sandstone|shale|limestone)\b", "", s)
    return re.sub(r"[^a-z]", "", s)


def read_osm(path):
    nodes, ways, units, faults = {}, {}, [], []
    cur = None; kind = None; nds = []; mem = []; oid = None
    for line in open(path, encoding="utf-8", errors="replace"):
        s = line.strip()
        if s.startswith("<node"):
            m = re.search(r"id = '(-?\d+)'.*lat='([^']*)' lon='([^']*)'", s)
            if m:
                nodes[m.group(1)] = (float(m.group(3)), float(m.group(2)))
            continue
        if s.startswith("<nd"):
            nds.append(re.search(r"ref\s*=\s*'(-?\d+)'", s).group(1)); continue
        if s.startswith("<member"):
            m = re.search(r"role='(\w*)' ref=\s*'(-?\d+)'", s)
            mem.append((m.group(1), m.group(2))); continue
        if s.startswith("<way") or s.startswith("<relation"):
            kind = "way" if s.startswith("<way") else "rel"
            cur = {}; nds = []; mem = []; oid = re.search(r"id = '(-?\d+)'", s).group(1); continue
        if s.startswith("<tag") and cur is not None:
            m = TAG.match(s)
            if m:
                cur[m.group(1)] = unesc(m.group(2))
            continue
        if s.startswith("</way") or s.startswith("</relation"):
            if kind == "way":
                ways[oid] = nds
            g = cur.get("geology")
            if g == "unit":
                try:
                    if kind == "way":
                        rings = [[nodes[n] for n in nds if n in nodes]]; inner = []
                    else:
                        rings = [[nodes[n] for n in ways.get(r, []) if n in nodes] for role, r in mem if role == "outer"]
                        inner = [[nodes[n] for n in ways.get(r, []) if n in nodes] for role, r in mem if role == "inner"]
                    polys = []
                    for r in rings:
                        if len(r) >= 3:
                            polys.append(Polygon(r, [h for h in inner if len(h) >= 3]) if len(rings) == 1 else Polygon(r))
                    geom = make_valid(MultiPolygon(polys) if len(polys) > 1 else polys[0]) if polys else None
                except Exception:
                    geom = None
                if geom is not None and not geom.is_empty:
                    units.append(dict(id=len(units), name=cur.get("name", ""), label=cur.get("geology:label", ""),
                                      strat=cur.get("strat_name", ""), age=cur.get("age", ""),
                                      agema=cur.get("age:ma", ""), color=cur.get("geology:color", "#cccccc"),
                                      cls=cur.get("geology:class", ""), geom=geom))
            elif g == "fault" and cur.get("ref:qfaults") and kind == "way":
                pts = [nodes[n] for n in nds if n in nodes]
                if len(pts) >= 2:
                    faults.append(dict(id=len(faults), name=cur.get("name", ""), qfault=cur["ref:qfaults"],
                                       geom=LineString(pts)))
            cur = None
    return units, faults


def read_mines(path):
    from osgeo import ogr
    ds = ogr.Open(path); lyr = ds.GetLayerByName("mine_points"); out = []
    for f in lyr:
        g = f.GetGeometryRef()
        d = f.GetField("description") or ""
        m = re.search(r"shown on the (.+?) topo map", d)
        out.append(dict(id=len(out), name=f.GetField("name") or "", mrds=f.GetField("ref:mrds") or "",
                        lon=g.GetX(), lat=g.GetY(), quad=m.group(1) if m else None))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--geo", required=True); ap.add_argument("--sd", required=True)
    ap.add_argument("--mines", required=True); ap.add_argument("--col-geom", required=True)
    ap.add_argument("--col-units", required=True)
    ap.add_argument("--state-bbox", nargs=4, type=float, default=[-109.06, 36.99, -102.04, 41.0])
    a = ap.parse_args()

    units, faults = read_osm(a.geo)
    print(f"units {len(units)}, Qfault lines {len(faults)}", flush=True)
    mines = read_mines(a.mines); print(f"mines {len(mines)}", flush=True)
    sd = json.load(open(a.sd)); print(f"strike-dip {len(sd)}", flush=True)

    state = box(*a.state_bbox)
    cg = json.load(open(a.col_geom))
    cg = cg.get("success", cg).get("data", cg)
    cu = json.load(open(a.col_units))
    cols = {}
    for f in cg["features"]:
        cid = str(f["properties"]["col_id"])
        if cid not in cu:
            continue
        geom = make_valid(shape(f["geometry"])).intersection(state)
        us = sorted(cu[cid]["units"], key=lambda u: (u["t_age"], u["b_age"]))
        byname = {}
        for i, u in enumerate(us):
            for k in ("strat_name_long", "unit_name", "Fm"):
                if u.get(k):
                    byname.setdefault(norm(u[k]), i)
        cols[cid] = dict(name=cu[cid]["name"], geom=geom, units=us, byname=byname,
                         lat=f["properties"].get("lat"), lng=f["properties"].get("lng"))
    print(f"columns {len(cols)} (of {len(cu)} in the unit file)", flush=True)

    # each unit -> its column (by a point inside it); nearest column if none contains it
    ids = list(cols); tree = STRtree([cols[c]["geom"] for c in ids])
    for u in units:
        p = u["geom"].representative_point(); u["lat"], u["lon"] = p.y, p.x
        hit = [ids[i] for i in tree.query(p, predicate="intersects")]
        u["col"] = hit[0] if hit else ids[tree.nearest(p)]
        u["key"] = norm(u["strat"]) if u["strat"] else ""
        u["in_col"] = bool(u["key"]) and u["key"] in cols[u["col"]]["byname"]
    print(f"units with a formation in their column: {sum(u['in_col'] for u in units)}", flush=True)
    pickle.dump(dict(units=units, faults=faults, mines=mines, sd=sd, cols=cols), open(a.out, "wb"))


if __name__ == "__main__":
    main()
