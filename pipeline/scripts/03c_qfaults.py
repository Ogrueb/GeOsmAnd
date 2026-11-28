#!/usr/bin/env python3
"""Add USGS Quaternary faults (Qfaults) to the geology lines.

Qfaults (USGS Quaternary Fault and Fold Database, public domain) says which
faults have moved in the last 1.6-2.6 million years, with an age class, a
slip-rate class and a name. Macrostrat's lines only say "fault".

What it does, in a bbox:
  1. reads the Qfaults GIS zip (shapefile or file geodatabase inside) with
     ogr2ogr, clipped to the bbox, in WGS84
  2. matches each Macrostrat fault from 03b_lines.py to a Qfault: a Macrostrat
     fault is a match when at least --min-overlap of its length lies within
     --tolerance metres of one Qfaults trace. The matched Macrostrat line
     keeps its geometry (it is usually the more detailed one) and gains the
     Qfaults tags.
  3. adds the parts of Qfaults traces that no matched Macrostrat fault covers
     as lines of their own (kind=fault, source Qfaults), so a Quaternary fault
     is drawn once, never twice. Pieces shorter than --min-piece are dropped.

Output properties added (geology_translation_qfaults.py maps them to tags):
  qf_activity   historic | holocene | late_quaternary | middle_late_quaternary
                | quaternary                      -> fault:activity
  qf_age        the database's own age text       -> fault:age
  qf_slip_rate  e.g. "<0.2 mm/yr", "0.2-1 mm/yr"  -> fault:slip_rate
  qf_slip_sense e.g. "Normal", "Strike slip"      -> fault:slip_sense
  qf_class      A | B (B: Quaternary age unproven) -> fault:qfaults_class
  qf_ref        Qfaults fault or section id       -> ref:qfaults
  qf_name       fault (and section) name          -> name (also set in 'name')
  qf_source     matched | qfaults                 (how the line got the tags)
Lines from Qfaults alone also get kind=fault, certainty, name and descrip, so
the existing pipeline handles them like any Macrostrat fault.

Field names differ between Qfaults releases, so each tag is looked up from a
list of candidate fields (case-insensitive); the field report on stderr says
which field fed which tag. Unknown layouts fail loudly instead of guessing.

Usage:
  03c_qfaults.py --zip raw/qfaults/Qfaults_GIS.zip --bbox W S E N \
      --lines work/<name>/lines.geojson -o work/<name>/lines.geojson
  (input and output may be the same file)
  --zip may also be an unpacked folder, a .shp or a .gdb.
Exit codes: 0 done (also when the zip is missing: warns, copies lines through),
1 the file could not be read or its fields are not recognised.
"""
import argparse, json, math, os, re, shutil, subprocess, sys, tempfile
from collections import Counter
from shapely.geometry import shape, mapping, box, LineString, MultiLineString
from shapely.ops import unary_union
from shapely.affinity import scale
from shapely.strtree import STRtree

# candidate field names per attribute, most specific first (case-insensitive)
FIELDS = {
    "name":     ["fault_name", "faultname", "name"],
    "section":  ["section_name", "sectionname", "section_na", "sec_name", "section"],
    "section_id": ["section_id", "sectionid", "section_nu"],
    "fault_id": ["fault_id", "faultid", "fault_num", "num", "fault_no"],
    "age":      ["age", "fault_age", "age_desc", "agecat", "age_cat", "acode"],
    "slip":     ["slip_rate", "sliprate", "slip_rat", "sliprate_c", "slipcode", "slip_code"],
    "sense":    ["slip_sense", "slipsense", "slip_sens", "sense", "fault_type"],
    "dipdir":   ["dip_direction", "dipdirection", "dip_direct", "dipdirecti", "dip_dir"],
    "class":    ["class", "fault_class", "qclass"],
    "url":      ["fault_url", "cfm_url", "url"],
    "accuracy": ["location_accuracy", "locationaccuracy", "location_a", "loc_accura", "accuracy", "linetype", "line_type"],
    "scale":    ["mapped_scale", "scale", "map_scale"],
}

# names 03b_lines.py gives unnamed lines ("Fault", "Normal fault (concealed)"): not worth keeping
GENERIC = re.compile(r"(?i)((normal|thrust|reverse|strike[- ]slip|detachment|high-angle|low-angle|"
                     r"oblique[- ]slip|overturned)\s+)?fault(\s*\((approximate|concealed|certain)\))?")
QF_KEYS = ["qf_source", "qf_activity", "qf_age", "qf_slip_rate", "qf_slip_sense", "qf_class", "qf_ref",
           "qf_name", "qf_url"]
ACTIVITY_ORDER = ["historic", "holocene", "late_quaternary", "middle_late_quaternary", "quaternary"]


def activity(age):
    """Qfaults age text -> fault:activity class, or '' if unknown."""
    a = (age or "").strip().lower()
    if not a:
        return ""
    if re.fullmatch(r"\d", a):           # old numeric age codes 1..5
        return {"1": "historic", "2": "holocene", "3": "late_quaternary",
                "4": "middle_late_quaternary", "5": "quaternary"}.get(a, "")
    if "histor" in a:
        return "historic"
    if "holocene" in a or "latest" in a or re.search(r"<\s*15[, ]?000|<\s*15\s*k", a):
        return "holocene"
    if "middle" in a or re.search(r"<\s*750[, ]?000|<\s*750\s*k", a):
        return "middle_late_quaternary"
    if "late" in a or re.search(r"<\s*130[, ]?000|<\s*130\s*k", a):
        return "late_quaternary"
    if "quaternary" in a or re.search(r"<\s*(1\.6|2\.6)\s*m", a):
        return "quaternary"
    return ""


def slip_rate(s):
    """Qfaults slip-rate text -> short class with units, or ''."""
    t = (s or "").strip().lower()
    if not t or "unspec" in t or "unknown" in t or t in ("0", "none"):
        return ""
    if re.fullmatch(r"\d", t):            # old numeric codes
        return {"1": "<0.2 mm/yr", "2": "0.2-1 mm/yr", "3": "1-5 mm/yr", "4": ">5 mm/yr"}.get(t, "")
    nums = re.findall(r"\d+(?:\.\d+)?", t)
    f = lambda x: ("%g" % float(x))
    if ("between" in t or "-" in t or " to " in t) and len(nums) >= 2:
        return f"{f(nums[0])}-{f(nums[1])} mm/yr"
    if nums and ("<" in t or "less" in t):
        return f"<{f(nums[0])} mm/yr"
    if nums and (">" in t or "great" in t or "more" in t):
        return f">{f(nums[0])} mm/yr"
    return s.strip()


def certainty(acc):
    a = (acc or "").lower()
    if "inferred" in a or "conceal" in a or "poor" in a:
        return "concealed"
    if "moderate" in a or "approx" in a or "1:250" in a or "1:500" in a or "1:1,000" in a or "1:2," in a:
        return "approximate"
    if "well" in a or "good" in a or "certain" in a or "1:24" in a or "1:100" in a:
        return "certain"
    return ""


def clean(v):
    v = "" if v is None else str(v).strip()
    return "" if v.lower() in ("", "none", "null", "n/a", "unnamed", "unspecified", "<null>") else v


def find_layer(src):
    """Name of the line layer that holds the faults."""
    r = subprocess.run(["ogrinfo", "-ro", "-q", src], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"Cannot read {src}: {r.stderr.strip()[-500:]}")
    layers = []
    for ln in r.stdout.splitlines():
        m = re.match(r"\s*\d+:\s*(.+?)(?:\s+\((.+)\))?\s*$", ln)
        if m:
            layers.append((m.group(1), (m.group(2) or "").lower()))
    if not layers:
        sys.exit(f"No layers found in {src}")
    lines = [l for l in layers if "line" in l[1]] or layers
    best = sorted(lines, key=lambda l: (("fault" not in l[0].lower()), ("fold" in l[0].lower()),
                                          ("_us" not in l[0].lower() and "us_" not in l[0].lower())))
    print("Qfaults layers: " + ", ".join(f"{n} ({t})" for n, t in layers) + f"; using {best[0][0]}",
          file=sys.stderr)
    return best[0][0]


def read_qfaults(path, bbox, layer=None):
    if os.path.isfile(path) and path.lower().endswith(".zip"):
        import zipfile
        names = zipfile.ZipFile(path).namelist()
        shp = [n for n in names if n.lower().endswith(".shp") and "qfault" in n.lower()]
        gdb = sorted({n.split(".gdb/")[0] + ".gdb" for n in names if ".gdb/" in n.lower()})
        inner = shp[0] if shp else gdb[0] if gdb else ""
        src = "/vsizip/" + os.path.abspath(path) + ("/" + inner if inner else "")
    else:
        src = path
    layer = layer or find_layer(src)
    W, S, E, N = bbox
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "q.geojson")
    r = subprocess.run(["ogr2ogr", "-f", "GeoJSON", out, src, layer, "-t_srs", "EPSG:4326",
                        "-spat", *map(str, bbox), "-spat_srs", "EPSG:4326",
                        "-clipdst", *map(str, bbox), "-nlt", "MULTILINESTRING", "-skipfailures"],
                       capture_output=True, text=True)
    if r.returncode or not os.path.exists(out):
        sys.exit(f"ogr2ogr could not read layer {layer} of {src}: {r.stderr.strip()[-800:]}")
    feats = json.load(open(out))["features"]
    shutil.rmtree(tmp, ignore_errors=True)
    return feats


def field_map(feats):
    keys = {}
    for f in feats[:2000]:
        for k in (f["properties"] or {}):
            keys.setdefault(k.lower(), k)
    fm = {}
    for attr, cands in FIELDS.items():
        for c in cands:
            if c in keys:
                fm[attr] = keys[c]
                break
    print("Qfaults fields: " + ", ".join(f"{a}<-{fm.get(a, '(none)')}" for a in FIELDS) +
          f"; all fields: {', '.join(sorted(keys.values()))}", file=sys.stderr)
    if feats and ("age" not in fm or ("name" not in fm and "fault_id" not in fm)):
        sys.exit("ERROR: the Qfaults file has no recognisable age, name or id field (see the field "
                 "list above). Add the field names to FIELDS in 03c_qfaults.py.")
    return fm


def qtags(p, fm):
    g = lambda a: clean(p.get(fm[a])) if a in fm else ""
    name, sec = g("name"), g("section")
    full = name + (f" ({sec} section)" if sec and sec.lower() not in name.lower() and
                   not sec.lower().endswith("section") else f" ({sec})" if sec and sec.lower() not in name.lower() else "")
    ref = re.sub(r"\.0$", "", g("fault_id"))
    sid = g("section_id")
    if ref and sid and re.fullmatch(r"[A-Za-z]{1,2}", sid):    # 2307 + a -> 2307a
        ref += sid.lower()
    elif not ref:
        ref = sid
    t = {"qf_activity": activity(g("age")), "qf_age": g("age"), "qf_slip_rate": slip_rate(g("slip")),
         "qf_slip_sense": g("sense"), "qf_class": g("class").replace("Class ", "").strip(),
         "qf_ref": ref, "qf_name": full.strip(), "qf_url": g("url")}
    if t["qf_age"].lower().startswith("class b"):
        t["qf_age"] = ""
    if t["qf_class"].upper() not in ("A", "B"):
        t["qf_class"] = ""
    m = re.search(r"1\s*:\s*([\d,]+)", g("scale"))
    denom = int(m.group(1).replace(",", "")) if m else 0
    sense = t["qf_slip_sense"].lower()
    kind = "fold" if sense in ("anticline", "syncline", "monocline") else "fault"
    return {k: v for k, v in t.items() if v}, certainty(g("accuracy")), g("dipdir"), kind, denom


def azimuth(x0, y0, x1, y1):
    return math.degrees(math.atan2(x1 - x0, y1 - y0)) % 180


def parallel(piece, q, max_angle=30):
    """True when a line piece runs along trace q (not across it)."""
    if piece.length == 0:
        return False
    (x0, y0), (x1, y1) = piece.coords[0], piece.coords[-1]
    if math.hypot(x1 - x0, y1 - y0) < 0.3 * piece.length:     # strongly bent: judge by length only
        return True
    d = q.project(piece.interpolate(0.5, normalized=True))
    a, b = q.interpolate(max(0, d - 150)), q.interpolate(min(q.length, d + 150))
    diff = abs(azimuth(x0, y0, x1, y1) - azimuth(a.x, a.y, b.x, b.y))
    return min(diff, 180 - diff) <= max_angle


def tolerance(denom, default):
    """Match distance in metres from the Qfaults trace's mapping scale.
    A 1:250,000 trace can sit 0.5 km or more off a 1:24,000 trace of the same fault."""
    if not denom:
        return default
    return max(100.0, min(1000.0, denom * 0.002))   # 1:24k 100 m, 1:100k 200 m, 1:250k 500 m


def merge_tags(tags_list):
    """Tags for a line matched to several Qfaults: youngest activity wins."""
    tags_list = [t for t in tags_list if t]
    if not tags_list:
        return {}
    rank = lambda t: ACTIVITY_ORDER.index(t["qf_activity"]) if t.get("qf_activity") in ACTIVITY_ORDER else 99
    return dict(sorted(tags_list, key=rank)[0])


def describe(t, dipdir="", kind="fault"):
    parts = [("Quaternary " + t.get("qf_slip_sense", "fold").lower() if kind == "fold"
              else "Quaternary fault") + " (USGS Qfaults)"]
    act = {"historic": "historic rupture", "holocene": "Holocene to latest Pleistocene (<15 ka)",
           "late_quaternary": "late Quaternary (<130 ka)",
           "middle_late_quaternary": "middle and late Quaternary (<750 ka)",
           "quaternary": "Quaternary (<1.6-2.6 Ma)"}.get(t.get("qf_activity", ""))
    if act:
        parts.append("last movement " + act)
    if t.get("qf_slip_rate"):
        parts.append("slip rate " + t["qf_slip_rate"])
    if t.get("qf_slip_sense") and kind == "fault":
        parts.append(t["qf_slip_sense"].lower() + " slip")
    if dipdir:
        parts.append("dips " + dipdir)
    if t.get("qf_class") == "B":
        parts.append("class B: Quaternary movement not proven")
    if t.get("qf_ref"):
        parts.append("Qfaults " + t["qf_ref"])
    return "; ".join(parts)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zip", required=True, help="Qfaults_GIS.zip (or a .shp/.gdb/folder)")
    ap.add_argument("--layer", help="layer name inside the file (default: the fault line layer)")
    ap.add_argument("--bbox", nargs=4, type=float, required=True, metavar=("W", "S", "E", "N"))
    ap.add_argument("--lines", help="lines.geojson from 03b_lines.py (optional)")
    ap.add_argument("--tolerance", type=float, default=400,
                    help="match distance in metres where a trace has no mapping scale (default 400); "
                         "otherwise 0.002 x the scale denominator, 100-1000 m (1:250,000 -> 500 m)")
    ap.add_argument("--min-overlap", type=float, default=0.5,
                    help="share of a Macrostrat fault's length that must lie near a Qfault (default 0.5)")
    ap.add_argument("--min-piece", type=float, default=200,
                    help="drop unmatched Qfaults pieces shorter than this, in metres (default 200)")
    ap.add_argument("--include-class-b", action="store_true",
                    help="also add class B structures (Quaternary age not shown) as new lines; "
                         "they always tag matched Macrostrat faults")
    ap.add_argument("-o", required=True)
    a = ap.parse_args()

    lines = json.load(open(a.lines))["features"] if a.lines and os.path.exists(a.lines) else []
    if not os.path.exists(a.zip):
        print(f"WARNING: {a.zip} not found; lines are written without Quaternary fault tags. "
              "Download https://earthquake.usgs.gov/static/lfs/nshm/qfaults/Qfaults_GIS.zip "
              "to add them.", file=sys.stderr)
        for f in lines:
            for k in QF_KEYS:
                f["properties"].setdefault(k, None)
        json.dump({"type": "FeatureCollection", "features": lines}, open(a.o, "w"))
        return

    raw = read_qfaults(a.zip, a.bbox, a.layer)
    fm = field_map(raw)
    W, S, E, N = a.bbox
    lat0 = math.radians((S + N) / 2)
    kx, ky = 111320 * math.cos(lat0), 110540          # metres per degree, local
    to_m = lambda g: scale(g, kx, ky, origin=(0, 0))
    to_deg = lambda g: scale(g, 1 / kx, 1 / ky, origin=(0, 0))

    Q = []          # (geom_m, tags, certainty, dipdir)
    for f in raw:
        if not f.get("geometry"):
            continue
        g = to_m(shape(f["geometry"]))
        if g.is_empty or g.length == 0:
            continue
        t, cert, dd, kind, denom = qtags(f["properties"] or {}, fm)
        Q.append((g, t, cert, dd, kind, tolerance(denom, a.tolerance)))
    stats = Counter()
    stats["qfaults traces in bbox"] = len(Q)
    if not Q:
        print("No Qfaults traces in this bbox.", file=sys.stderr)
    qtree = STRtree([q[0] for q in Q]) if Q else None
    qbuf = [q[0].buffer(q[5], cap_style=2) for q in Q]
    maxtol = max([q[5] for q in Q] or [0])

    def tag(p, hits, part_of=False):
        t = merge_tags([Q[i][1] for i in hits])
        own = p.get("name") or ""
        p.update(t)
        p["qf_source"] = "matched"
        if t.get("qf_name"):
            if own and own.lower() != t["qf_name"].lower() and not GENERIC.fullmatch(own):
                p["descrip"] = "; ".join(x for x in (own, p.get("descrip")) if x)
            p["name"] = t["qf_name"]
        p["descrip"] = "; ".join(x for x in (describe(t, Q[hits[0]][3]), p.get("descrip")) if x)
        stats["macrostrat faults tagged" + (" (Quaternary part split off)" if part_of else "")] += 1
        stats["  " + (t.get("qf_activity") or "class B")] += 1

    cover = []      # Macrostrat fault geometry (m) near Qfaults: those Qfaults parts are not drawn again
    out = []
    for f in lines:
        p = dict(f["properties"])
        g = to_m(shape(f["geometry"])) if p.get("kind") == "fault" and Q else None
        if g is None or g.length == 0:
            out.append({"type": "Feature", "properties": p, "geometry": f["geometry"]})
            continue
        L = g.length
        near = {}
        for i in qtree.query(g.buffer(maxtol)):
            i = int(i)
            if Q[i][4] != "fault":
                continue
            inter = g.intersection(qbuf[i])
            inter = unary_union([x for x in getattr(inter, "geoms", [inter])
                                 if x.geom_type == "LineString" and parallel(x, Q[i][0])] or [LineString()])
            if inter.length >= min(a.min_piece, 0.5 * L):
                near[i] = inter
        if not near:
            out.append({"type": "Feature", "properties": p, "geometry": f["geometry"]})
            continue
        hits = sorted(near, key=lambda i: -near[i].length)
        inside = unary_union(list(near.values()))
        share = inside.length / L
        if share >= a.min_overlap:
            tag(p, hits)                       # most of the line is Quaternary: tag it whole
            cover.append(g)
            out.append({"type": "Feature", "properties": p, "geometry": f["geometry"]})
            continue
        # a long Macrostrat fault of which only a stretch is Quaternary: split off that stretch
        from shapely.ops import linemerge
        lines_q = [x for x in getattr(inside, "geoms", [inside]) if x.geom_type == "LineString" and x.length > 0]
        rest = g.difference(inside.buffer(1, cap_style=2))
        lines_r = [x for x in getattr(rest, "geoms", [rest]) if x.geom_type == "LineString" and x.length > 0]
        cover.append(g)
        if lines_r:
            gr = linemerge(lines_r) if len(lines_r) > 1 else lines_r[0]
            out.append({"type": "Feature", "properties": dict(p), "geometry": mapping(to_deg(gr))})
        if lines_q:
            gq = linemerge(lines_q) if len(lines_q) > 1 else lines_q[0]
            pq = dict(p)
            tag(pq, hits, True)
            out.append({"type": "Feature", "properties": pq, "geometry": mapping(to_deg(gq))})

    ctree = STRtree(cover) if cover else None
    for i, (g, t, cert, dd, kind, tol) in enumerate(Q):
        if t.get("qf_class") == "B" and not a.include_class_b:
            stats["class B not added as new lines"] += 1
            continue
        rest = g
        near = [cover[j] for j in ctree.query(g.buffer(tol))] if ctree is not None and kind == "fault" else []
        if near:
            rest = g.difference(unary_union(near).buffer(tol, cap_style=2))
        parts = [x for x in getattr(rest, "geoms", [rest]) if x.geom_type == "LineString" and x.length >= a.min_piece]
        if not parts:
            stats["qfaults fully covered by macrostrat"] += 1
            continue
        geom = to_deg(MultiLineString(parts) if len(parts) > 1 else parts[0])
        sense = t.get("qf_slip_sense", "").lower()
        name = t.get("qf_name") or ("Quaternary " + (sense if kind == "fold" else "fault"))
        if cert in ("approximate", "concealed") and not t.get("qf_name"):
            name += f" ({cert})"
        p = {"kind": kind, "certainty": cert, "name": name, "descrip": describe(t, dd, kind),
             "source_id": "qfaults", "line_id": "qf:" + (t.get("qf_ref") or str(i)), **t, "qf_source": "qfaults"}
        out.append({"type": "Feature", "properties": p, "geometry": mapping(geom)})
        if kind == "fold" and sense in ("anticline", "syncline"):
            p["fold"] = sense
        stats[f"qfaults {kind}s added" + (" (partly drawn by Macrostrat)" if near else "")] += 1
    # every feature carries every qf_* key, so later SQL selects work even in a bbox with no
    # Quaternary faults
    for f in out:
        for k in QF_KEYS:
            f["properties"].setdefault(k, None)
    json.dump({"type": "FeatureCollection", "features": out}, open(a.o + ".tmp", "w"))
    os.replace(a.o + ".tmp", a.o)
    print(dict(stats), file=sys.stderr)


if __name__ == "__main__":
    main()
