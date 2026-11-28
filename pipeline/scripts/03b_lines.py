#!/usr/bin/env python3
"""Tag Macrostrat lines and keep only those that match the chosen unit polygons.

Where map sources overlap, 02_merge keeps one source per place. Lines are
clipped the same way: a line from source S is kept only inside (a 60 m buffer
of) the polygons kept from source S, so two maps never draw the same fault.

Output properties (become OSM tags in geology_translation.py):
  kind       fault | fold | dike      (contacts and shorelines are dropped:
                                       polygon edges already show contacts)
  fold       anticline | syncline     (folds only)
  overturned yes                      (folds only, when the source says so)
  certainty  certain | approximate | concealed
  name       the source's name, else the type, e.g. 'Fault (concealed)'
  descrip, source_id, line_id

Usage: 03b_lines.py raw/<name>/lines.geojson work/<name>/enriched.geojson W S E N work/<name>/lines.geojson
"""
import json, sys, re
from collections import defaultdict, Counter
from shapely.geometry import shape, mapping, box
from shapely.ops import unary_union
from fcio import iter_features

lines_f, units_f, W, S, E, N, out = sys.argv[1], sys.argv[2], *map(float, sys.argv[3:7]), sys.argv[7]
bb = box(W, S, E, N)
by_src = defaultdict(list)
for f in iter_features(units_f):   # streamed: the units file is large
    by_src[f["properties"]["source_id"]].append(shape(f["geometry"]).buffer(0))
area = {s: unary_union(g).buffer(0.0006).intersection(bb) for s, g in by_src.items()}

def certainty(t):
    t = t.lower()
    if "conceal" in t or "inferred" in t:
        return "concealed"
    if "approx" in t:
        return "approximate"
    if "certain" in t or "known" in t:
        return "certain"
    return ""

feats, stats = [], Counter()
for f in json.load(open(lines_f))["features"]:
    p = f["properties"]; typ = (p.get("type") or "").lower()
    if typ in ("anticline", "syncline") or typ.endswith((" anticline", " syncline")):
        kind = "fold"
        typ = "anticline" if "anticline" in typ else "syncline"
    elif "fault" in typ:            # fault, normal fault, thrust fault, ...
        kind = "fault"
    elif typ == "dike":
        kind = "dike"
    else:
        stats["dropped " + typ] += 1; continue
    a = area.get(p["source_id"])
    if a is None:
        stats["other source"] += 1; continue
    g = shape(f["geometry"]).intersection(a)
    if g.is_empty or g.length == 0:
        stats["outside kept area"] += 1; continue
    text = " ".join([p.get("name") or "", p.get("descrip") or ""])
    name = (p.get("name") or "").strip()
    # generic names such as "Fault - Certain" are a type, not a name
    if re.fullmatch(r"(?i)((normal|thrust|reverse|strike[- ]slip|detachment|high-angle|low-angle)\s+)?(fault|anticline|syncline)[^A-Za-z]*(type unspecified)?[-, ]*(certain|concealed|approximate)?.*", name) and kind != "dike":
        name = ""
    if kind == "dike":
        name = re.sub(r"\s*dike--.*", " dike", name)  # "PEKpc dike--Older felsic..." -> "PEKpc dike"
    full = (p.get("name") or "").strip()
    desc = "; ".join(dict.fromkeys(t for t in (full, (p.get("descrip") or "").strip()) if t))
    props = {"kind": kind, "certainty": certainty(text), "descrip": desc,
             "source_id": p["source_id"], "line_id": p["line_id"]}
    if kind == "fold":
        props["fold"] = typ
        if "overturned" in text.lower():
            props["overturned"] = "yes"
    # unnamed lines get their type as name, so a tap card says what the line is
    if not name:
        name = ("Overturned " + typ if props.get("overturned") else typ).capitalize()
        if props["certainty"] in ("approximate", "concealed"):
            name += " (" + props["certainty"] + ")"
    props["name"] = name
    if g.geom_type == "GeometryCollection":
        g = unary_union([x for x in g.geoms if "Line" in x.geom_type])
    feats.append({"type": "Feature", "properties": props, "geometry": mapping(g)})
    stats[kind + " " + props["certainty"]] += 1
json.dump({"type": "FeatureCollection", "features": feats}, open(out, "w"))
print(dict(stats), file=sys.stderr)
