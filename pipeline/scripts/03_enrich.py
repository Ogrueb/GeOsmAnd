#!/usr/bin/env python3
"""Add lith names, an age string and geology:class to Macrostrat polygons.

Macrostrat's 'lith' text field is often empty; the 'liths' array of lith_ids
is filled. This resolves the ids against /defs/lithologies and derives:
  lith           semicolon list of lithology names (existing text kept first)
  age            best_int_name, else "t_int_name - b_int_name" (or one name)
  age_ma         "t_age-b_age" in Ma
  geology_class  igneous | metamorphic | sedimentary | unconsolidated | unknown
                 (class of the first/dominant lith; Quaternary sedimentary
                  units entirely younger than 2.6 Ma, or text lith 'unconsolidated',
                  become 'unconsolidated')

  fill           Macrostrat colour snapped to the web-safe cube, e.g. 'ffcc99'
                 (the field style matches it with 216 fixed rules)
  scale          large | medium | small (the source map's scale)
  source_map     "<map name> (<year>)" of the source map, for attribution

Usage: 03_enrich.py work/merged.geojson raw/lithologies.json work/enriched.geojson [work/sources_kept.json]
"""
import json, os, re, sys
from collections import Counter
from fcio import iter_features, write_features

src, lithfile, out = sys.argv[1:4]
liths = {d["lith_id"]: d for d in json.load(open(lithfile))["success"]["data"]}
srcs = {}
if len(sys.argv) > 4:
    srcs = {u["source_id"]: f'{u["name"]} ({u["ref_year"]})' for u in json.load(open(sys.argv[4]))}


def websafe(hexcol):
    """Snap #RRGGBB to the 216-colour web-safe cube (00,33,..,ff per channel)."""
    h = (hexcol or "").lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", h):
        return ""
    return "".join("%02x" % (round(int(h[i:i + 2], 16) / 51) * 51) for i in (0, 2, 4))


def fmt(x):
    return ("%g" % x) if isinstance(x, (int, float)) else ""


def enrich(f):
    p = f["properties"]
    ids = p.get("liths") or []
    names = [liths[i]["name"] for i in ids if i in liths]
    text = (p.get("lith") or "").strip()
    # keep the source's own lith text first; add resolved names it lacks
    names = [n for n in names if n.lower() not in text.lower()]
    lith = "; ".join(dict.fromkeys(([text] if text else []) + names))
    if p.get("best_int_name"):
        age = p["best_int_name"]
    elif p.get("t_int_name") and p.get("b_int_name") and p["t_int_name"] != p["b_int_name"]:
        age = f'{p["t_int_name"]} - {p["b_int_name"]}'
    else:
        age = p.get("t_int_name") or p.get("b_int_name") or ""
    cls = liths[ids[0]]["class"] if ids and ids[0] in liths else "unknown"
    if cls == "sedimentary" and isinstance(p.get("t_age"), (int, float)) and p.get("b_age", 99) is not None \
            and p["b_age"] <= 2.6:
        cls = "unconsolidated"
    if "unconsolidated" in (p.get("lith") or "").lower():
        cls = "unconsolidated"  # e.g. talus: text lith only, no lith ids
    f["properties"] = {
        "map_id": p["map_id"],
        "source_id": p["source_id"],
        "name": p.get("name") or "",
        "strat_name": p.get("strat_name") or "",
        "age": age,
        "age_ma": f'{fmt(p.get("t_age"))}-{fmt(p.get("b_age"))}',
        "lith": lith,
        "descrip": (p.get("descrip") or "").strip(),
        "color": p.get("color") or "",
        "geology_class": cls,
        "fill": websafe(p.get("color")),
        "scale": p.get("scale") or "",
        "source_map": srcs.get(p["source_id"], ""),
    }
    classes[cls] += 1
    return f


# streamed feature by feature (Utah's merged file is 800 MB)
classes = Counter()
write_features(out + ".tmp", (enrich(f) for f in iter_features(src)))
os.replace(out + ".tmp", out)
print(classes, file=sys.stderr)
