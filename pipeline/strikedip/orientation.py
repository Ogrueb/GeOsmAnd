#!/usr/bin/env python3
"""Turn GeMS orientation points (strike and dip) into pre-rotated map features.

OsmAnd render styles cannot rotate an icon, so each measurement is drawn as
real geometry built here. It then turns with the map in compass mode and
lines up with contours and trails.

For each measurement:
  kind=dip_point      a point at the measurement: the style draws a small dot
                      icon and the dip ("64°") beside it, and it carries the
                      full record for the tap card. OsmAnd opens a card only
                      from a drawn icon or point label (phone tests v13, v18:
                      invisible tap squares and text along lines don't respond)
  kind=strike         ~60 m line along strike, centred on the point
  kind=dip_tick       ~18 m line from the centre, pointing down-dip
                      (vertical: a tick on both sides; horizontal: no strike
                      line, a cross instead)
  kind=dip_bar        overturned bedding only: a short bar across the end of
                      the tick
  kind=dip_triangle   foliation only: a filled triangle instead of a tick
  kind=dip_outline    the same triangle as a closed line: OsmAnd skips small
                      polygons on the phone (v18: triangles only from z20), the
                      outline line is always drawn

Input: any mix of
  * GeMS databases (.gdb, .gpkg) or shapefiles with an OrientationPoints layer,
  * CSV releases such as Horton and Caine 2019 (Planar_Features.csv),
  * Macrostrat map-point responses (.json from /geologic_units/map/points,
    saved by fetch_points.py; CC BY 4.0),
  * NPS Geologic Resources Inventory attitude layers (*_Geologic_Attitude_
    Observation_Localities: Feature_Type, Strike_Trend, Dip_Plunge, Source_Map)
    and USGS ARC/INFO-era point layers (PTTYPE, STRIKE, DIP), also inside a
    zip as /vsizip/... paths.
A source given as @inputs.json (written by fetch_points.py) expands to all of
its entries; an entry may set layer, srs (for files without a .prj) and
skip_source_maps.
Where two sources hold the same measurement (within DEDUP_M metres, strike
and dip within 10 degrees), the one listed first wins; list the source with
richer records (unit names) first.
GeMS layers: GeMS fields used: Type, Azimuth (strike, right-hand
rule, so dip direction = Azimuth + 90), Inclination, LocationConfidenceMeters,
IdentityConfidence, MapUnit, OrientationPoints_ID. Legacy layers with
STRIKE/DIP/DIPDIR style fields are read too.

Data: USGS geologic maps are public domain. Each source is named on the tap card.

Usage (python with GDAL bindings, e.g. python3.12):
  orientation.py out.geojson [--bbox W S E N] [--report r.json] label=path [label=path ...]
  e.g. orientation.py out.geojson "USGS (Horton and Caine 2019)=Planar_Features.csv" \
          "Workman et al. 2018, USGS SIM 3399, via Macrostrat=raw/strikedip/macrostrat_208.json"
"""
import json, math, sys, re
from collections import Counter
from osgeo import ogr, osr

DEDUP_M = 150.0      # same attitude this close in an earlier source = duplicate
# v18: at 40/12/10 m the symbols showed only from z16 and triangles from z20
STRIKE_M, TICK_M, BAR_M, TRI_M = 60.0, 18.0, 12.0, 16.0
CARD = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]


def card(az):
    return CARD[int(((az % 360) + 22.5) // 45) % 8]


def classify(t):
    """Map a source's type text to (symbol kind, tap-card label), or None to skip.
    Kinds: bedding, overturned, vertical, horizontal, foliation, strike_only.
    Veins, dikes, fault planes, joints and axial planes are skipped: the
    milestone is bedding and foliation."""
    t = (t or "").lower()
    if any(w in t for w in ("joint", "vein", "dike", "fault", "axial", "lineation")):
        return None
    fol = any(w in t for w in ("foliation", "cleavage", "schistosity", "gneissic"))
    bed = "bed" in t
    if not (fol or bed):
        return None
    what = "Foliation" if fol else "Bedding"
    if "dip unknown" in t or "unspecified" in t:
        return "strike_only", what + " (dip not given)"
    if "overturn" in t:
        return "overturned", "Overturned bedding"
    if "horizontal" in t:
        return "horizontal", "Horizontal " + what.lower()
    if "vertical" in t:
        return "vertical", "Vertical " + what.lower()
    return ("foliation", what) if fol else ("bedding", what)


def csv_rows(path):
    """Rows of a CSV release such as Horton and Caine 2019 (USGS, doi:10.5066/P96RZ6H8).
    Strike is right-hand rule, as the release's metadata states for its Strike and
    Dip fields (dip direction is 90 degrees clockwise from strike), so it is used as given.
    Two Georgetown rows carry dips of 95 and 99, flagged in Notes as likely misprints.
    Optional env vars: QUADS (comma list) keeps only those Source values;
    BBOX ("W S E N") keeps only points inside it."""
    import csv, os
    quads = [q.strip() for q in os.environ.get("QUADS", "").split(",") if q.strip()]
    bb = [float(v) for v in os.environ.get("BBOX", "").split()] or None
    for r in csv.DictReader(open(path, encoding="utf-8-sig")):
        if quads and r.get("Source") not in quads:
            continue
        if bb and not (bb[0] <= float(r["Long_WGS84"]) <= bb[2] and bb[1] <= float(r["Lat_WGS84"]) <= bb[3]):
            continue
        yield r


def field(f, names):
    keys = {k.lower(): k for k in f.keys()}
    for n in names:
        if n.lower() in keys:
            v = f.GetField(keys[n.lower()])
            if v not in (None, ""):
                return v
    return None


def offset(lon, lat, az, d):
    a = math.radians(az)
    return (lon + d * math.sin(a) / (111320 * math.cos(math.radians(lat))),
            lat + d * math.cos(a) / 110574)


def line(*pts):
    return {"type": "LineString", "coordinates": [list(p) for p in pts]}


def build(lon, lat, kind, strike):
    """Return [(feature kind, geometry)] for one measurement."""
    dipdir = (strike + 90) % 360
    out = []
    if kind == "horizontal":   # a cross, no strike direction
        for a in (0, 90):
            out.append(("dip_tick", line(offset(lon, lat, a, STRIKE_M / 4), offset(lon, lat, a + 180, STRIKE_M / 4))))
        return out
    out.append(("strike", line(offset(lon, lat, strike, STRIKE_M / 2), offset(lon, lat, strike + 180, STRIKE_M / 2))))
    if kind == "strike_only":
        return out
    if kind == "vertical":
        out.append(("dip_tick", line(offset(lon, lat, dipdir, TICK_M * 0.75), offset(lon, lat, dipdir + 180, TICK_M * 0.75))))
    elif kind == "foliation":
        w = offset(lon, lat, strike, TRI_M / 2.5)
        ring = [list(w), list(offset(lon, lat, dipdir, TRI_M)), list(offset(lon, lat, strike + 180, TRI_M / 2.5)), list(w)]
        out.append(("dip_triangle", {"type": "Polygon", "coordinates": [ring]}))
        # outline a touch inside the fill: identical rings would be merged into one way by ogr2osm
        cx, cy = sum(p[0] for p in ring[:3]) / 3, sum(p[1] for p in ring[:3]) / 3
        out.append(("dip_outline", {"type": "LineString",
                                    "coordinates": [[cx + (p[0] - cx) * 0.92, cy + (p[1] - cy) * 0.92] for p in ring]}))
    else:
        end = offset(lon, lat, dipdir, TICK_M)
        out.append(("dip_tick", line((lon, lat), end)))
        if kind == "overturned":
            out.append(("dip_bar", line(offset(*end, strike, BAR_M / 2), offset(*end, strike + 180, BAR_M / 2))))
    return out


def macrostrat_rows(path):
    """Points saved from Macrostrat's /geologic_units/map/points (CC BY 4.0).
    strike follows the right-hand rule and dip_dir is given; the type text is
    point_type plus the map's own symbol description, e.g. 'bedding
    overturned bedding-showing strike and dip'."""
    d = json.load(open(path))
    feats = d["success"]["data"]["features"] if "success" in d else d.get("features", d)
    for f in feats:
        p = f["properties"]
        x, y = f["geometry"]["coordinates"][:2]
        yield {"lon": x, "lat": y, "type": f"{p.get('point_type') or ''} {p.get('comments') or ''}",
               "strike": p.get("strike"), "dip": p.get("dip"), "unit": None, "quad": None,
               "ref": f"macrostrat:{p.get('point_id')}", "dipdir": p.get("dip_dir")}


def records(path, opts=None):
    """Yield dicts with lon, lat, type, strike, dip, unit, quad from a GeMS
    database / shapefile (OrientationPoints), an NPS GRI attitude layer,
    a CSV release or a Macrostrat response. opts: layer, srs, skip_source_maps."""
    opts = opts or {}
    if path.lower().endswith(".json"):
        yield from macrostrat_rows(path)
        return
    if path.lower().endswith(".csv"):
        for r in csv_rows(path):
            yield {"lon": float(r["Long_WGS84"]), "lat": float(r["Lat_WGS84"]), "type": r["Str_Type"],
                   "strike": r["Strike"], "dip": r["Dip"], "unit": r.get("Unit_Name") or r.get("Unit_Sym"),
                   "quad": r.get("Source"), "ref": r.get("OBJECTID"), "dipdir": None}
        return
    wgs = osr.SpatialReference(); wgs.ImportFromEPSG(4326)
    wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ds = ogr.Open(path)
    if ds is None:
        sys.exit(f"cannot open {path}")
    names = [ds.GetLayerByIndex(i).GetName() for i in range(ds.GetLayerCount())]
    want = opts.get("layer") or next((nm for nm in names if any(k in nm.lower().replace("_", "")
                                      for k in ("orientationpoints", "attitudeobservation"))), names[0])
    lyr = ds.GetLayerByName(want)
    if opts.get("srs"):
        srs = osr.SpatialReference(); srs.SetFromUserInput(opts["srs"])
    else:
        srs = lyr.GetSpatialRef()
    if srs:
        srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr = osr.CoordinateTransformation(srs, wgs) if srs else None
    skip = tuple(opts.get("skip_source_maps") or ())
    for f in lyr:
        submap = field(f, ["Source_Map"])
        if skip and submap and str(submap).startswith(skip):
            continue
        g = f.GetGeometryRef()
        if g is None:
            continue
        g = g.Clone()
        if tr:
            g.Transform(tr)
        dip = field(f, ["Inclination", "Dip", "Dip_Plunge"])
        if dip is not None and float(dip) > 90:
            dip = None       # GRI writes 99 for "dip amount unspecified"
        yield {"lon": g.GetX(), "lat": g.GetY(), "type": field(f, ["Type", "Str_Type", "PTTYPE", "Feature_Type"]),
               "strike": field(f, ["Azimuth", "Strike", "Strike_Trend"]), "dip": dip,
               "unit": field(f, ["MapUnit", "Unit_Name"]), "quad": None, "map": submap,
               "ref": field(f, ["OrientationPoints_ID", "OBJECTID"]), "dipdir": field(f, ["DipDirection", "DIPDIR"])}


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("sources", nargs="+", help="label=path, most detailed first")
    ap.add_argument("--bbox", nargs=4, type=float, metavar=("W", "S", "E", "N"))
    ap.add_argument("--report", help="write counts per source and kind to this JSON file")
    ap.add_argument("--outline", help="keep only measurements inside this polygon (GeoJSON), e.g. the state's border")
    a = ap.parse_args()
    import os
    inside = None
    if a.outline:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
        from outline import Outline
        inside = Outline(a.outline).contains_xy
    feats, stats, per_src = [], Counter(), {}
    outside = Counter()      # per source: measurements outside --outline (not in by_source)
    kept = {}      # grid cell -> [(lon, lat, strike, dip)] for the duplicate check
    cell = lambda lon, lat: (int(lon * 200), int(lat * 200))   # about 400 m x 550 m

    def duplicate(lon, lat, az, dip):
        cx, cy = cell(lon, lat)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for x, y, a2, d2 in kept.get((cx + dx, cy + dy), ()):
                    if (math.hypot((x - lon) * 111320 * math.cos(math.radians(lat)), (y - lat) * 110574) <= DEDUP_M
                            and abs((a2 - az + 180) % 360 - 180) <= 10
                            and (dip is None or d2 is None or abs(d2 - dip) <= 10)):
                        return True
        return False

    todo = []
    for s in a.sources:
        if s.startswith("@"):
            todo += [(i["label"], i["path"], i) for i in json.load(open(s[1:]))]
        else:
            label, path = s.split("=", 1) if "=" in s else (path_name(s), s)
            todo.append((label, path, {}))
    for label, path, opts in todo:
        sc = per_src.setdefault(label, Counter())
        mine = []
        for r in records(path, opts):
            if a.bbox and not (a.bbox[0] <= r["lon"] <= a.bbox[2] and a.bbox[1] <= r["lat"] <= a.bbox[3]):
                continue
            if inside and not inside(r["lon"], r["lat"]):
                stats["outside outline"] += 1; outside[label] += 1; continue
            c = classify(r["type"])
            if c is not None and c[0] == "horizontal" and r["strike"] in (None, ""):
                r["strike"] = 0      # a horizontal bed has no strike; the cross ignores it
            if c is None or r["strike"] in (None, ""):
                stats["skipped " + (r["type"] or "?").strip()] += 1; sc["skipped"] += 1; continue
            kind, nice = c
            az = float(r["strike"]) % 360
            dip = float(r["dip"]) if r["dip"] not in (None, "") else None
            if r["dipdir"] not in (None, "") and ((float(r["dipdir"]) - az) % 360) > 180:
                az = (az + 180) % 360        # legacy data: make it right-hand rule
            if duplicate(r["lon"], r["lat"], az, dip):
                sc["duplicate of an earlier source"] += 1; continue
            mine.append((r["lon"], r["lat"], az, dip))
            if dip is None and kind in ("bedding", "foliation", "overturned"):
                kind, nice = "strike_only", nice + " (dip not given)"
            elif dip is not None and dip >= 89.5 and kind in ("bedding", "foliation"):
                kind, nice = "vertical", "Vertical " + nice.lower()
            elif dip is not None and dip < 0.5 and kind in ("bedding", "foliation"):
                kind, nice = "horizontal", "Horizontal " + nice.lower()
            dipdir = (az + 90) % 360
            if kind == "horizontal":
                name, lab, desc = nice, "0°", nice
            elif kind == "vertical":
                name, lab, desc = f"{nice}, strike {az:.0f}°", "90°", f"Strike {az:.0f}°, vertical"
            elif kind == "strike_only":
                name, lab, desc = f"{nice}, strike {az:.0f}°", "", f"Strike {az:.0f}°, dip not given on the source map"
            else:
                name, lab = f"{nice}, dip {dip:.0f}° {card(dipdir)}", f"{dip:.0f}°"
                desc = f"Strike {az:.0f}°, dip {dip:.0f}° toward {dipdir:.0f}° ({card(dipdir)})"
            src = f"{r['quad']} quad, " if r["quad"] else (f"{r['map']}, " if r.get("map") else "")
            parts = [desc] + ([f"in {r['unit']}"] if r["unit"] else []) + [f"from {src}{label}"]
            base = {"name": name, "descrip": "; ".join(parts), "orientation": kind, "source": label,
                    "strike": f"{az:.0f}", "dip": lab, "ref": str(r["ref"] or "")}
            # the point: dot icon, dip label and the tap card
            feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [r["lon"], r["lat"]]},
                          "properties": dict(base, kind="dip_point")})
            for k, geom in build(r["lon"], r["lat"], kind, az):
                feats.append({"type": "Feature", "geometry": geom, "properties": dict(base, kind=k)})
            stats[kind] += 1; sc[kind] += 1
        # a source's own points are never duplicates of each other: register after the source
        for lon, lat, az, dip in mine:
            kept.setdefault(cell(lon, lat), []).append((lon, lat, az, dip))
    json.dump({"type": "FeatureCollection", "features": feats}, open(a.out, "w"))
    n = sum(v for k, v in stats.items() if not k.startswith("skipped") and k != "outside outline")
    print(f"{n} measurements -> {len(feats)} features", dict(stats), file=sys.stderr)
    for k, v in per_src.items():
        print(f"  {k}: {dict(v)}", file=sys.stderr)
    if a.report:
        json.dump({"measurements": n, "outside_outline": stats.get("outside outline", 0),
                   "outside_outline_by_source": dict(outside),
                   "by_kind": {k: v for k, v in stats.items() if not k.startswith("skipped") and k != "outside outline"},
                   "skipped_types": {k[8:]: v for k, v in stats.items() if k.startswith("skipped")},
                   "by_source": per_src}, open(a.report, "w"), indent=1, ensure_ascii=False)


def path_name(p):
    return p.rstrip("/").split("/")[-1]


if __name__ == "__main__":
    main()
